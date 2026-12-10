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
import json
from mamma_mia import (
        add_mission,
        create_campaign,
        create_interpolator,
        create_mission,
        create_platform,
        create_trajectory,
        fly,
        get_data,
    )

def simulate():
    from mamma_mia import parcels_argo_builder as pab
    parser = argparse.ArgumentParser(description="Run the simulation.")
    parser.add_argument(
        "--spec_file",
        required=True,
        help="Path to the simulation spec TOML file",
    )
    args = parser.parse_args()
    pab.simulate(spec_file=args.spec_file)

def build_interpolator():
    from mamma_mia import create_interpolator, get_extent
    parser = argparse.ArgumentParser(description="Run the simulation.")
    parser.add_argument(
        "--spec_file",
        required=True,
        help="Path to the pipeline spec TOML file",
    )
    args = parser.parse_args()
    stores = get_extent(spec_file=args.spec_file)
    create_interpolator(mission=stores)

def run_pipeline():
    parser = argparse.ArgumentParser(description="Run the simulation.")
    parser.add_argument(
        "--spec_file",
        required=True,
        help="Path to the pipeline spec TOML file",
    )
    parser.add_argument(
        "--workspace_file",
        required=True,
        help="Path to the workspace file",
    )
    args = parser.parse_args()

    with open(args.workspace_file,"r", encoding="utf-8") as f:
        workspace = json.load(f)

    config_dict = {
        "spec_file": args.spec_file,
        "mission_name": workspace['fields']['input_pipe_mission_name'].strip(),
        "summary": workspace['fields']['input_pipe_summary'].strip(),
        "apply_obs_error": workspace['fields']['input_pipe_obs_error'],
        "mission_time_step": int(workspace['fields']['input_pipe_timestep'].strip()),
        "campaign_name": workspace['fields']['input_pipe_campaign_name'].strip(),
        "description": workspace['fields']['input_pipe_campaign_desc'].strip(),
        "output_zarr": workspace['fields']['input_pipe_zarr'].strip()
    }

    pipeline_worker = Worker(config_dict, spec_file=args.spec_file)
    pipeline_worker.run()


class Worker():
    def __init__(self,config_dict, spec_file):
        super().__init__()
        self.config = config_dict
        self.spec_file = spec_file

    def run(self):
        print("[INFO] Step 1/7: Creating trajectories from spec...")
        trajectories = create_trajectory(spec_file=str(self.spec_file))

        print("[INFO] Step 2/7: Creating platform...")
        platform = create_platform(spec_file=str(self.spec_file))

        print("[INFO] Step 3/7: Initializing mission...")
        missions = create_mission(
            platform=platform,
            trajectory=trajectories,
            mission_name=self.config["mission_name"],
            summary=self.config["summary"],
            apply_obs_error=self.config["apply_obs_error"],
            mission_time_step=self.config["mission_time_step"]
        )

        print("[INFO] Step 4/7: Fetching ocean data...")
        missions = get_data(mission=missions)

        print("[INFO] Step 5/7: Creating interpolators...")
        interpolators = create_interpolator(mission=missions)

        print("[INFO] Step 6/7: Flying missions (advection & sensor simulation)...")
        missions = fly(mission=missions, interpolators=interpolators)

        print("[INFO] Step 7/7: Creating campaign and exporting to Zarr...")
        campaign = create_campaign(
            campaign_name=self.config["campaign_name"],
            description=self.config["description"],
        )
        campaign = add_mission(campaign=campaign, mission=missions)

        output_zarr = self.config["output_zarr"]
        campaign.to_zarr(output_zarr, "w", consolidated=False)