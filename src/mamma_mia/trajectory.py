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

import tomllib
from typing import overload

import numpy as np
import pandas as pd
import xarray as xr
from loguru import logger

from mamma_mia.exceptions import UnsupportedTrajectory


def _parse_time(values) -> np.ndarray:
    series = pd.Series(values)
    if pd.api.types.is_datetime64_any_dtype(series):
        return np.asarray(series, dtype="datetime64[ns]")
    return np.asarray(
        pd.to_datetime(series, format="%d/%m/%Y %H:%M:%S"), dtype="datetime64[ns]"
    )


def __open_ds(path: str) -> xr.Dataset:
    if path[-3:] == ".nc":
        ds = xr.open_dataset(path)
    elif path[-4:] == ".csv":
        ds = pd.read_csv(path)
    elif path[-5:] == ".zarr":
        ds = xr.open_dataset(path, engine="zarr")
    else:
        extension = path.split(".")[-1]
        raise UnsupportedTrajectory(f"trajectory file type: {extension} is not supported")
    return ds


def __open_spec(spec_file: str) -> dict:
    """
    open toml file and return a dict containing specification
    """
    with open(spec_file, "rb") as f:
        raw = tomllib.load(f)
    return raw["specification"]


def __create_traj(ds, spec):
    # Extract and clean navigation coordinates
    lat = np.array(ds[spec["navigation"]["latitude"]], dtype=np.float64)
    lon = np.array(ds[spec["navigation"]["longitude"]], dtype=np.float64)
    depth = np.array(ds[spec["navigation"]["depth"]], dtype=np.float64)
    time = _parse_time(ds[spec["navigation"]["time"]])

    # Interpolate any NaNs in the coordinate arrays
    lat = pd.Series(lat).interpolate().to_numpy()
    lon = pd.Series(lon).interpolate().to_numpy()
    depth = pd.Series(depth).interpolate().to_numpy()

    coords = {
        "time": time,
        "latitude": ("time", lat),
        "longitude": ("time", lon),
        "depth": ("time", depth),
    }

    data_vars = {}
    try:
        data_vars["pitch"] = (
            "time",
            np.array(ds[spec["navigation"]["pitch"]], dtype=np.float64),
        )
    except KeyError:
        logger.warning("pitch key not found in trajectory dataset")
    try:
        data_vars["roll"] = (
            "time",
            np.array(ds[spec["navigation"]["roll"]], dtype=np.float64),
        )
    except KeyError:
        logger.warning("roll key not found in trajectory dataset")
    try:
        data_vars["yaw"] = (
            "time",
            np.array(ds[spec["navigation"]["yaw"]], dtype=np.float64),
        )
    except KeyError:
        logger.warning("yaw key not found in trajectory dataset")
    trajectory = xr.Dataset(data_vars=data_vars, coords=coords)

        # Get first and last *valid* (non-NaT) time values
    time_vals = trajectory.time.values
    valid_times = time_vals[~pd.isnull(time_vals)]
    if len(valid_times) == 0:
        raise ValueError("trajectory contains no valid (non-NaT) time values")
    t_start = valid_times[0]
    t_end = valid_times[-1]
    # write geospatial attributes to allow world search
    if spec["environment"]["extent"]:
        trajectory.attrs.update({
            "geospatial_bounds_crs": "EPSG:4326",
            "geospatial_bounds_vertical_crs": "EPSG:5831",
            "geospatial_lat_max": spec["environment"]["extent"]["geospatial_lat_max"],
            "geospatial_lat_min": spec["environment"]["extent"]["geospatial_lat_min"],
            "geospatial_lat_units": "degrees",
            "geospatial_lon_max": spec["environment"]["extent"]["geospatial_lon_max"],
            "geospatial_lon_min": spec["environment"]["extent"]["geospatial_lon_min"],
            "geospatial_lon_units": "degrees",
            "geospatial_vertical_max": spec["environment"]["extent"]["geospatial_vertical_max"],
            "geospatial_vertical_min": 0,
            "geospatial_vertical_units": "m",
            "time_coverage_start": spec["environment"]["extent"]["time_coverage_start"],
            "time_coverage_end": spec["environment"]["extent"]["time_coverage_end"],
        })
    else:
        trajectory.attrs.update({
            "geospatial_bounds_crs": "EPSG:4326",
            "geospatial_bounds_vertical_crs": "EPSG:5831",
            "geospatial_lat_max": float(trajectory.latitude.max()),
            "geospatial_lat_min": float(trajectory.latitude.min()),
            "geospatial_lat_units": "degrees",
            "geospatial_lon_max": float(trajectory.longitude.max()),
            "geospatial_lon_min": float(trajectory.longitude.min()),
            "geospatial_lon_units": "degrees",
            "geospatial_vertical_max": float(trajectory.depth.max()),
            "geospatial_vertical_min": float(trajectory.depth.min()),
            "geospatial_vertical_units": "m",
            "time_coverage_start": str(np.datetime_as_string(t_start, unit="s")),
            "time_coverage_end": str(np.datetime_as_string(t_end, unit="s")),
        })

    return trajectory


@overload
def create_trajectory(spec_file: str) -> xr.Dataset: ...


@overload
def create_trajectory(spec_file: str) -> list[xr.Dataset]: ...


def create_trajectory(spec_file: str) -> list[xr.Dataset]:
    spec = __open_spec(spec_file)
    try:
        traj_dim = spec["trajectory"]["dimension"]
    except KeyError:
        return _create_trajectory(spec_file=spec_file)
    if traj_dim == "":
        return _create_trajectory(spec_file=spec_file)
    return _create_trajectory(spec_file=spec_file, multi_traj=True)


def _create_trajectory(spec_file: str, multi_traj: bool = False) -> xr.Dataset:
    """
    Create a trajectory Dataset from a TOML specification file.

    Reads navigation data from a source file (NetCDF, Zarr, or CSV) as
    specified in the TOML config, maps user-defined variable names to
    standardised navigation parameters, and interpolates any NaN values.
    Sufficient valid data between gaps is assumed for interpolation to
    produce reliable results.

    Parameters
    ----------
    spec_file : str
        Path to the TOML specification file, which defines the path to the
        source navigation data file, its format, and the mapping of variable
        names to standard navigation parameters (e.g. latitude, longitude,
        depth, time). Defaults to an empty string.

    Returns
    -------
    xr.Dataset
        A trajectory Dataset with standardised navigation parameter names
        and NaN values interpolated, compatible with the MAMMA MIA mission
        framework and suitable for passing to `create_mission`.
    """
    logger.info(f"creating a trajectory dataset using spec file {spec_file}")

    spec = __open_spec(spec_file)
    ds = __open_ds(path=spec["trajectory"]["path"])
    if multi_traj is True:
        return [
            __create_traj(ds.isel(trajectory=i), spec)
            for i in range(len(ds[spec["trajectory"]["dimension"]]))
        ]
    else:
        return __create_traj(ds, spec)
