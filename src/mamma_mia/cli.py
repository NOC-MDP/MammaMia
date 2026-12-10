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
import argparse


def simulate():
    from mamma_mia import parcels_argo_builder as pab
    parser = argparse.ArgumentParser(description="Run the simulation.")
    parser.add_argument(
        "--spec_file",
        default="simulation_spec.toml",
        help="Path to the simulation spec TOML file (default: simulation_spec.toml)",
    )
    args = parser.parse_args()
    pab.simulate(spec_file=args.spec_file)

def build_interpolator():
    from mamma_mia import create_interpolator, get_extent
    parser = argparse.ArgumentParser(description="Run the simulation.")
    parser.add_argument(
        "--spec_file",
        default="pipeline_mission_spec.toml",
        help="Path to the pipeline spec TOML file (default: pipeline_mission_spec.toml)",
    )
    args = parser.parse_args()
    stores = get_extent(spec_file=args.spec_file)
    create_interpolator(mission=stores)
