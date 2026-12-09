# Copyright 2025 National Oceanography Centre
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#  http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from pathlib import Path
from typing import overload

import numpy as np
import pyinterp
import pyinterp.backends.xarray
import pyinterp.fill as fill
import xarray as xr
import xesmf as xe
from loguru import logger
import pickle
import os
import threading

from mamma_mia.exceptions import UnknownZarrStore

def _fill_masked(da, nx=3, ny=3, passes=2):
    """Fill NaNs so no interpolation window contains masked cells.

    1. carry the deepest valid value downward (below-seabed cells)
    2. loess-fill horizontally at each depth level / time step (land, coasts)
    """
    def find(candidates):
        return next(d for d in da.dims if d.lower() in candidates)

    lon_d = find({"lon", "longitude"})
    lat_d = find({"lat", "latitude"})
    dep_d = find({"depth", "deptht", "depthu", "depthv", "depthw", "z"})
    time_d = find({"time", "time_counter"})

    da = da.transpose(lon_d, lat_d, dep_d, time_d).load()  # loads lazy/zarr data
    da = da.ffill(dep_d)

    lon_vals = da[lon_d].values
    is_global = (lon_vals.max() - lon_vals.min()) > 300  # only wrap if ~global
    lon_axis = pyinterp.Axis(lon_vals, is_circle=is_global)
    lat_axis = pyinterp.Axis(da[lat_d].values)
    z_axis = pyinterp.Axis(da[dep_d].values)

    data = da.values.astype("float64")  # copy
    for t in range(data.shape[3]):
        vol = data[..., t]
        for _ in range(passes):
            if not np.isnan(vol).any():
                break
            grid3d = pyinterp.Grid3D(lon_axis, lat_axis, z_axis, vol)
            vol = fill.loess(grid3d, nx=nx, ny=ny)
        data[..., t] = vol

    return da.copy(data=data)


def interpolate(
    interpolators: dict,
    coords: dict,
) -> dict:
    """
    Interpolate geophysical fields at the given coordinates.

    Parameters
    ----------
    interpolators : dict
        Mapping of field names to interpolator objects, where each interpolator
        accepts spatial and temporal coordinates and returns sampled values.
    coords : dict
        Sampling coordinates at which to evaluate each interpolator. Values may
        be single floats or datetime strings, lists of floats or datetime
        strings, or NumPy arrays of ``float64`` or ``datetime64[ns]``.
        Expected keys:

        .. code-block:: python

            {
                "latitude":  [26.834],
                "longitude": [-15.142],
                "depth":     [25.0],
                "time":      ["2023-03-03T00:00:00"],
            }

    Returns
    -------
    dict
        Mapping of field names to interpolated values, with one output entry
        per interpolator keyed by the same name.
    """
    dtypes = {"time": "datetime64[ns]"}
    # convert input values into numpy arrays if they aren't already
    numpy_point = {
        k: np.atleast_1d(np.asarray(v, dtype=dtypes.get(k))) for k, v in coords.items()
    }
    # run through interpolator
    interpolated_data = {
        key: interp.quadrivariate(numpy_point) for key, interp in interpolators.items()
    }

    return interpolated_data

GEO_KEYS = (
    "geospatial_bounds_crs",
    "geospatial_bounds_vertical_crs",
    "geospatial_lat_min",
    "geospatial_lat_max",
    "geospatial_lon_min",
    "geospatial_lon_max",
    "geospatial_vertical_min",
    "geospatial_vertical_max",
)

@overload
def create_interpolator(mission: xr.DataTree, cache: bool) -> dict: ...


@overload
def create_interpolator(mission: list[xr.DataTree], cache: bool) -> list[dict]: ...


@overload
def create_interpolator(mission: dict, cache: bool) -> dict: ...


def create_interpolator(mission: xr.DataTree | list[xr.DataTree] | dict, cache: bool = True) -> dict | list[dict]:
    if isinstance(mission, dict):
        return _create_interpolator(stores=mission,cache=cache)
    elif isinstance(mission, list):
        interpolators = []
        for m in mission:
            interpolators.append(_create_interpolator(mission=m, cache=cache))
        return interpolators
    else:
        return _create_interpolator(mission=mission,cache=cache)



# one object per cache file, shared by every mission in this Python process
_REGISTRY: dict = {}
_REGISTRY_LOCK = threading.Lock()


def clear_interpolator_registry() -> None:
    """Drop the registry's references (disk cache is left alone)."""
    with _REGISTRY_LOCK:
        _REGISTRY.clear()


def _get_shared(pkl_path: str, store: dict):
    """Return the interpolator from memory, else disk, else build it."""
    key = os.path.abspath(pkl_path)
    with _REGISTRY_LOCK:
        if key in _REGISTRY:
            logger.info(f"reusing in-memory interpolator {key}")
            return _REGISTRY[key]

        if os.path.isfile(key):
            logger.info(f"loading cached interpolator {key}")
            with open(key, "rb") as f:
                interp = pickle.load(f)
        else:
            interp = _build_interpolator(store)
            if interp is None:
                return None
            # write then rename, so a crash can't leave a truncated pickle
            tmp = f"{key}.{os.getpid()}.tmp"
            with open(tmp, "wb") as f:
                pickle.dump(interp, f, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp, key)

        _REGISTRY[key] = interp
        return interp


def _build_interpolator(store: dict):
    """Build one Grid4D. Returns None if the data are too coarse."""
    path = store["store"]
    name = store["variable_name"]
    if path.endswith(".nc"):
        ds = xr.open_dataset(path)
    elif path.endswith(".zarr"):
        ds = xr.open_zarr(store=path)
    else:
        raise UnknownZarrStore(f"unknown store {path}")

    with ds:
        if not store["regrid"]:
            var = _fill_masked(ds[name])
        else:
            if (ds["nav_lat"].sizes["x"] == 1 or ds["nav_lon"].sizes["x"] == 1
                    or ds.sizes["time_counter"] <= 1):
                logger.warning(f"{path}: resolution too low to interpolate")
                return None
            depth_dim = next(
                (d for d in ("deptht", "depthu", "depthv", "depthw") if d in ds.dims),
                None,
            )
            if depth_dim is None:
                raise ValueError(f"No recognised depth dimension: {list(ds.dims)}")
            r = ds.rename({depth_dim: "depth", "time_counter": "time",
                           "nav_lon": "lon", "nav_lat": "lat"})
            lat, lon = r["lat"], r["lon"]
            target = xr.Dataset({
                "latitude": (["latitude"], np.linspace(
                    float(lat.min()), float(lat.max()), lat.sizes["y"])),
                "longitude": (["longitude"], np.linspace(
                    float(lon.min()), float(lon.max()), lon.sizes["x"])),
            })
            # regrid only the variable that is actually used
            regridder = xe.Regridder(
                r[name], target, method="bilinear", ignore_degenerate=True
            )
            var = regridder(r[name]).assign_coords(time=r["time"])
            var["time"] = var["time"].astype("datetime64[ns]")
            var["latitude"].attrs["units"] = "degrees_north"
            var["longitude"].attrs["units"] = "degrees_east"
            var = _fill_masked(var)  # already casts to float64

        return pyinterp.backends.xarray.Grid4D(var, geodetic=True)


def _create_interpolator(mission: xr.DataTree | None = None,
                         stores: dict | None = None,
                         cache: bool = True) -> dict:
    """Return {store_key: Grid4D}. With cache=True, objects are shared."""
    if not stores:
        if mission is None:
            raise ValueError("Either mission or stores must be provided")
        stores = mission.attrs["stores"]
    if cache:
        os.makedirs("interp_cache", exist_ok=True)

    interpolators = {}
    for store_key, store in stores.items():
        if cache:
            stem = Path(store["store"]).stem
            interp = _get_shared(f"interp_cache/{stem}_{store_key}.pkl", store)
        else:
            interp = _build_interpolator(store)
        if interp is not None:
            interpolators[store_key] = interp
    return interpolators
