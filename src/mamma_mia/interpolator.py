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


def _create_interpolator(mission: xr.DataTree | None = None, stores: dict | None = None, cache: bool = True) -> dict:
    """
    Create a pyinterp 4D interpolator covering all downloaded data stores.

    Interpolators are built from store attributes sourced either from a mission
    DataTree (which includes a trajectory node) or from a bare stores dictionary
    produced by a simulator integration. If any data source requires regridding,
    this is performed internally before the interpolator is constructed.

    Parameters
    ----------
    mission : xr.DataTree, optional
        A mission DataTree as returned by `create_mission`, from which store
        attributes and trajectory information are extracted. Must contain a
        trajectory node with associated data store metadata. Either `mission`
        or `stores` must be provided.
    stores : dict, optional
        A dictionary of data stores generated directly by a simulator
        integration, used as an alternative to providing a full mission
        DataTree. Either `mission` or `stores` must be provided.

    cache: bool, optional
        By default an interpolator cache is created so any future compatible missions do
        not need to rebuild it. Set to false to disable. 
    Returns
    -------
    dictionary containing pyinterp interpolators
        A 4D interpolator (latitude, longitude, depth, time) constructed
        for all available data stores, ready to be passed to `fly` or
        `interpolate`.
        
    """
    if stores is None:
        stores = {}
    if mission is not None:
        logger.info(f"creating interpolator for mission {mission.attrs['name']}")
    else:
        logger.info("creating interpolator")
    # empty dict evaluates to false
    if not stores:
        if mission is None:
            raise ValueError("Either mission or stores must be provided")
        stores = mission.attrs["stores"]
    interpolator = {}

    for store_key, store in stores.items():
        if store_key in interpolator:
            logger.info(f"store key: {store_key} already exists in interpolator, skipping build")
            continue
        if store["store"].endswith(".nc"):
            ds = xr.open_dataset(store["store"])
        elif store["store"].endswith(".zarr"):
            ds = xr.open_zarr(store=store["store"])
        else:
            raise UnknownZarrStore(f"unknown store {store['store']}")
        # if regridding is needed
        if store["regrid"]:
            logger.info(
                f"dataset {store['store']} needs regridding, performing now"
            )
            if ds["nav_lat"].sizes["x"] == 1:
                logger.warning(
                    "dataset latitude dimension length = 1, cannot interpolate, likely too low resolution"
                )
                continue
            if ds["nav_lon"].sizes["x"] == 1:
                logger.warning(
                    "dataset longitude dimension length = 1, cannot interpolate, likely too low resolution"
                )
                continue
            if ds["time_counter"].sizes["time_counter"] <= 1:
                logger.warning(
                    "dataset time dimension length = 1, cannot interpolate, likely too low resolution"
                )
                continue
            # rename time and depth dimensions to be consistent
            # depths can be named t u or v depending on their grid
            # rename time and depth dimensions to be consistent
            # depths can be named t, u, v, or w depending on their grid
            depth_variants = ["deptht", "depthu", "depthv", "depthw"]
            depth_dim = next((d for d in depth_variants if d in ds.dims), None)

            if depth_dim is None:
                raise ValueError(
                    f"No recognised depth dimension found. Got: {list(ds.dims)}"
                )

            ds = ds.rename(
                {
                    depth_dim: "depth",
                    "time_counter": "time",
                    "nav_lon": "lon",
                    "nav_lat": "lat",
                }
            )

            lat = ds["lat"]
            lon = ds["lon"]

            # reduce arrays to get max and min values
            latmin = lat.reduce(np.min, dim=["x", "y"]).values
            latmax = lat.reduce(np.max, dim=["x", "y"]).values
            lonmin = lon.reduce(np.min, dim=["x", "y"]).values
            lonmax = lon.reduce(np.max, dim=["x", "y"]).values
            # Define a regular grid with 1D lat/lon arrays
            target_lat = np.linspace(latmin, latmax, lat.sizes["y"])
            target_lon = np.linspace(lonmin, lonmax, lon.sizes["x"])
            # Create a target grid dataset
            target_grid = xr.Dataset(
                {
                    "latitude": (["latitude"], target_lat),
                    "longitude": (["longitude"], target_lon),
                }
            )
            # Example: regrid only data variables that depend on lat/lon
            data_vars = [v for v in ds.data_vars if {"x", "y"} <= set(ds[v].dims)]
            # Loop and regrid each variable
            ds_regridded = xr.Dataset()
            for var2 in data_vars:
                if isinstance(var2, str) and "time" in var2:
                    continue
                regridder = xe.Regridder(
                    ds[var2], target_grid, method="bilinear", ignore_degenerate=True
                )
                ds_regridded[var2] = regridder(ds[var2])
            ds_regridded = ds_regridded.assign_coords(time=ds.time)

            # # Create a regridder object to go from curvilinear to regular grid
            # Add units to latitude and longitude coordinates
            ds_regridded["latitude"].attrs["units"] = "degrees_north"
            ds_regridded["longitude"].attrs["units"] = "degrees_east"
            # Convert all float32 variables in the dataset to float64 and rename to ds
            ds = ds_regridded.astype("float64")
            ds["time"] = ds["time"].astype("datetime64[ns]")
            logger.success("regridding successful")

        var = ds[store["variable_name"]]
        var = _fill_masked(var)
        # check to see if interpolator has been cached and either load or build
        if cache:
            # build prefix for interpolator using store name.
            pickle_prefix = Path(store["store"]).stem

            pkl_path = f"interp_cache/{pickle_prefix}_{store_key}.pkl"
            # make cache dir if it doesn't already exist
            os.makedirs("interp_cache", exist_ok=True)
            if os.path.isfile(pkl_path):
                logger.info("found interpolator matching store key in cache, loading now..")
                with open(pkl_path,"rb") as f:
                    interpolator[store_key] = pickle.load(f)
                logger.success("interpolator loaded successfully")
            else:
                logger.info("no suitable interpolated cached, builing now....")
                interpolator[store_key] = pyinterp.backends.xarray.Grid4D(var, geodetic=True)
                logger.success("interpolator created successfully, caching now...")
                with open(pkl_path,"wb") as f:
                    pickle.dump(interpolator[store_key], f, protocol=pickle.HIGHEST_PROTOCOL)
                logger.info("interpolator cached successfully")
        else:
            interpolator[store_key] = pyinterp.backends.xarray.Grid4D(var, geodetic=True)

    return interpolator
