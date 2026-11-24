import sys
import re
from pathlib import Path
import xarray as xr
from datetime import datetime,timedelta
from dateutil.relativedelta import relativedelta

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QLabel, QPushButton, QTextEdit, QSplitter, 
    QFileDialog, QComboBox, QGroupBox, QTabWidget, 
    QTableWidget, QTableWidgetItem, QMessageBox, 
    QLineEdit, QCheckBox, QScrollArea, QFormLayout, QProgressBar
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal

from PyQt6.QtGui import QIcon, QPixmap

import matplotlib
matplotlib.use('QtAgg')
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from matplotlib.figure import Figure
import cartopy.crs as ccrs
import cartopy.feature as cfeature

# Attempt to import mamma_mia modules

from mamma_mia import parcels_argo_builder as pab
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


class StreamRedirector:
    """Redirects writes to stdout/stderr and emits them via a PyQt signal."""
    def __init__(self, signal):
        self.signal = signal

    def write(self, text):
        if text.strip():  # Avoid emitting empty newlines
            self.signal.emit(text.strip())

    def flush(self):
        pass


class SimulationWorker(QThread):
    """Background worker thread to run the simulation without locking up the PyQt GUI."""
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, output_dir_str, spec_filename, toml_content):
        super().__init__()
        self.output_dir_str = output_dir_str
        self.spec_filename = spec_filename
        self.toml_content = toml_content

    def run(self):
        original_stdout = sys.stdout
        original_stderr = sys.stderr
        redirector = StreamRedirector(self.log_signal)
        sys.stdout = redirector
        sys.stderr = redirector

        try:
            out_path = Path(self.output_dir_str)
            self.log_signal.emit(f"[INFO] Creating target directory:\n       {out_path.resolve()}")
            out_path.mkdir(parents=True, exist_ok=True)

            toml_path = out_path / self.spec_filename
            self.log_signal.emit(f"[INFO] Saving TOML specification: {toml_path.name}")
            with open(toml_path, "w", encoding="utf-8") as f:
                f.write(self.toml_content)

            self.log_signal.emit("[INFO] Initializing parcels_argo_builder simulation...")

            if pab is not None:
                self.log_signal.emit(f"[INFO] Executing pab.simulate(spec_file='{toml_path}')...")
                _ = pab.simulate(spec_file=str(toml_path))
                
                self.log_signal.emit("[SUCCESS] Simulation completed successfully!")
                self.finished_signal.emit(True, f"Simulation complete! Outputs saved in: {out_path.resolve()}")
            else:
                import time
                for step in range(1, 4):
                    time.sleep(0.8)
                    print(f"[PROGRESS] Step {step}/3: Processing particle advection loop...")
                self.log_signal.emit(f"[SUCCESS] (Mock Mode) Simulation complete. Results stored in {out_path.name}")
                self.finished_signal.emit(True, f"Mock simulation complete in: {out_path.resolve()}")

        except Exception as e:
            err_msg = str(e)
            self.log_signal.emit(f"[ERROR] Simulation failed: {err_msg}")
            self.finished_signal.emit(False, err_msg)
        finally:
            sys.stdout = original_stdout
            sys.stderr = original_stderr


class PipelineWorker(QThread):
    """Background worker thread to run the full mamma_mia pipeline without locking the GUI."""
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, config_dict, pipeline_toml_content):
        super().__init__()
        self.config = config_dict
        self.pipeline_toml_content = pipeline_toml_content

    def run(self):
        original_stdout = sys.stdout
        original_stderr = sys.stderr
        redirector = StreamRedirector(self.log_signal)
        sys.stdout = redirector
        sys.stderr = redirector

        try:
            spec_file = Path(self.config["spec_file"])
            self.log_signal.emit(f"[INFO] Saving pipeline specification TOML to: {spec_file}")
            spec_file.parent.mkdir(parents=True, exist_ok=True)
            with open(spec_file, "w", encoding="utf-8") as f:
                f.write(self.pipeline_toml_content)

            self.log_signal.emit(f"[INFO] Using specification file: {spec_file}")

            if create_trajectory is not None:
                self.log_signal.emit("[INFO] Step 1: Creating trajectories from spec...")
                trajectories = create_trajectory(spec_file=str(spec_file))

                self.log_signal.emit("[INFO] Step 2: Creating platform...")
                platform = create_platform(spec_file=str(spec_file))

                self.log_signal.emit("[INFO] Step 3: Initializing mission...")
                missions = create_mission(
                    platform=platform,
                    trajectory=trajectories,
                    mission_name=self.config["mission_name"],
                    summary=self.config["summary"],
                    apply_obs_error=self.config["apply_obs_error"],
                    mission_time_step=self.config["mission_time_step"]
                )

                self.log_signal.emit("[INFO] Step 4: Fetching ocean data...")
                missions = get_data(mission=missions)

                self.log_signal.emit("[INFO] Step 5: Creating interpolators...")
                interpolators = create_interpolator(mission=missions)

                self.log_signal.emit("[INFO] Step 6: Flying missions (advection & sensor simulation)...")
                missions = fly(mission=missions, interpolators=interpolators)

                self.log_signal.emit("[INFO] Step 7: Creating campaign and exporting to Zarr...")
                campaign = create_campaign(
                    campaign_name=self.config["campaign_name"],
                    description=self.config["description"],
                )
                campaign = add_mission(campaign=campaign, mission=missions)
                
                output_zarr = self.config["output_zarr"]
                campaign.to_zarr(output_zarr, "w", consolidated=False)

                self.log_signal.emit(f"[SUCCESS] Pipeline executed successfully! Campaign exported to {output_zarr}")
                self.finished_signal.emit(True, f"Pipeline complete! Output stored at: {output_zarr}")
            else:
                import time
                steps = [
                    "Creating trajectories...",
                    "Creating platform...",
                    "Creating mission...",
                    "Fetching observation data...",
                    "Creating interpolators...",
                    "Running simulation flight...",
                    "Exporting campaign to Zarr..."
                ]
                for i, step_desc in enumerate(steps, 1):
                    time.sleep(0.6)
                    print(f"[PROGRESS] Step {i}/7: {step_desc}")
                self.log_signal.emit("[SUCCESS] (Mock Mode) Pipeline executed successfully!")
                self.finished_signal.emit(True, f"Mock pipeline complete! Output stored at: {self.config['output_zarr']}")

        except Exception as e:
            err_msg = str(e)
            self.log_signal.emit(f"[ERROR] Pipeline execution failed: {err_msg}")
            self.finished_signal.emit(False, err_msg)
        finally:
            sys.stdout = original_stdout
            sys.stderr = original_stderr


class MapCanvas(FigureCanvas):
    """Matplotlib canvas embedded in PyQt, configured for Cartopy North Polar Stereo."""
    def __init__(self, parent=None, width=5, height=5, dpi=100):
        self.proj = ccrs.NorthPolarStereo(central_longitude=0.0)
        self.fig = Figure(figsize=(width, height), dpi=dpi)
        self.axes = self.fig.add_subplot(111, projection=self.proj)
        super().__init__(self.fig)
        self.setParent(parent)
        self.init_map()
        
    def init_map(self):
        self.axes.set_extent([-180, 180, 60, 90], crs=ccrs.PlateCarree())
        self.axes.add_feature(cfeature.LAND, facecolor='#e0e0e0')
        self.axes.add_feature(cfeature.OCEAN, facecolor='#f0f8ff')
        self.axes.add_feature(cfeature.COASTLINE, linewidth=0.8, edgecolor='#333333')
        self.axes.gridlines(draw_labels=False, linestyle='--', color='gray', alpha=0.5)
        self.fig.tight_layout()


class ColorbarCanvas(FigureCanvas):
    """Dedicated compact canvas for rendering the colorbar legend in the left panel."""
    def __init__(self, parent=None, width=4, height=1.0, dpi=100):
        self.fig = Figure(figsize=(width, height), dpi=dpi)
        self.axes = self.fig.add_axes([0.15, 0.45, 0.75, 0.3])
        super().__init__(self.fig)
        self.setParent(parent)
        self.axes.set_visible(False)
        self.fig.tight_layout()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Mamma Mia Toolbox - Simulation & Payload")
        self.resize(1400, 900)
        self.dtree = None
        self.plotted_collections = []
        self.sim_thread = None
        self.pipeline_thread = None
        
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        
        self.init_tab0_welcome()
        self.init_tab3_config()
        self.init_tab2_generator()
        self.init_tab4_pipeline()
        self.init_tab1_viewer()

        # Set the default active tab shown on startup (0 = first tab visually)
        self.tabs.setCurrentIndex(0)

    def init_tab0_welcome(self):
        tab0 = QWidget()
        main_layout = QVBoxLayout(tab0)
        main_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.setSpacing(20)

        # 1. App Logo (using QPixmap)
        self.logo_label = QLabel()
        pixmap = QPixmap("docs/images/mammamia_logo.png")
        
        if not pixmap.isNull():
            self.logo_label.setPixmap(
                pixmap.scaled(
                    256, 256,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
            )
        else:
            # Fallback text if the image file isn't found
            self.logo_label.setText("[ MAMMA MIA LOGO ]")
            self.logo_label.setStyleSheet("font-size: 20px; font-weight: bold; color: #2b7a78;")
        
        self.logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(self.logo_label)

        # 2. App Title & Subtitle
        self.title_label = QLabel("Mamma Mia Toolbox")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setStyleSheet("font-size: 26px; font-weight: bold; color: #1e1e1e;")
        main_layout.addWidget(self.title_label)

        self.subtitle_label = QLabel("Simulation & Payload Mission Suite")
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle_label.setStyleSheet("font-size: 14px; color: #666666;")
        main_layout.addWidget(self.subtitle_label)

        # 3. Quick Welcome Description / Hint
        self.desc_label = QLabel(
            "Welcome! This tab acts as your dashboard overview.<br>"
            "Navigate to other tabs above to configure trajectories, run simulations, or analyze payloads."
        )
        self.desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.desc_label.setStyleSheet("font-size: 12px; color: #888888; margin-top: 10px;")
        main_layout.addWidget(self.desc_label)

        # Add to tab widget with an icon and label
        self.tabs.insertTab(0, tab0, QIcon("path_to_your_icon.ico"), "Home")

    def init_tab1_viewer(self):
        tab1 = QWidget()
        main_layout = QHBoxLayout(tab1)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)
        
        control_panel = QWidget()
        control_layout = QVBoxLayout(control_panel)
        
        dtree_group = QGroupBox("Campaign DataTree Navigation")
        dtree_layout = QVBoxLayout(dtree_group)
        self.open_dtree_btn = QPushButton("Open Campaign.zarr (DataTree)...")
        self.open_dtree_btn.clicked.connect(self.load_datatree)
        dtree_layout.addWidget(self.open_dtree_btn)
        
        dtree_layout.addWidget(QLabel("1. Select Mission Node:"))
        self.mission_combo = QComboBox()
        self.mission_combo.currentIndexChanged.connect(self.update_sensor_list)
        dtree_layout.addWidget(self.mission_combo)
        
        dtree_layout.addWidget(QLabel("2. Select Sensor Dataset (e.g., ctd):"))
        self.sensor_combo = QComboBox()
        self.sensor_combo.currentIndexChanged.connect(self.update_parameter_list)
        dtree_layout.addWidget(self.sensor_combo)
        
        dtree_layout.addWidget(QLabel("3. Select Parameter to Color-map:"))
        self.param_combo = QComboBox()
        dtree_layout.addWidget(self.param_combo)
        
        self.plot_btn = QPushButton("Plot Sensor Parameter on Map")
        self.plot_btn.clicked.connect(self.plot_sensor_parameter)
        dtree_layout.addWidget(self.plot_btn)
        
        self.clear_map_btn = QPushButton("Clear Map")
        self.clear_map_btn.clicked.connect(self.clear_map)
        dtree_layout.addWidget(self.clear_map_btn)
        
        control_layout.addWidget(dtree_group)
        control_layout.addWidget(QLabel("<b>Execution Log</b>"))
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        control_layout.addWidget(self.log_output)
        
        control_layout.addWidget(QLabel("<b>Colorbar Legend</b>"))
        self.cbar_canvas = ColorbarCanvas(self)
        control_layout.addWidget(self.cbar_canvas)
        
        splitter.addWidget(control_panel)
        
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        self.canvas = MapCanvas(self)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        right_layout.addWidget(self.toolbar)
        right_layout.addWidget(self.canvas)
        splitter.addWidget(right_panel)
        splitter.setSizes([400, 1000])
        
        self.tabs.addTab(tab1, "Payload Sensor Viewer")

    def init_tab2_generator(self):
        tab2 = QWidget()
        main_layout = QHBoxLayout(tab2)
        
        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)
        
        gen_control_panel = QWidget()
        gen_control_layout = QVBoxLayout(gen_control_panel)
        
        points_group = QGroupBox("Collated Waypoints & Timestamps")
        points_layout = QVBoxLayout(points_group)
        
        points_layout.addWidget(QLabel("Click points on the map to add coordinates:"))
        
        self.points_table = QTableWidget(0, 3)
        self.points_table.setHorizontalHeaderLabels(["Latitude (°N)", "Longitude (°E)", "Timestamp (UTC)"])
        self.points_table.horizontalHeader().setStretchLastSection(True)
        points_layout.addWidget(self.points_table)
        
        btn_layout = QHBoxLayout()
        self.remove_point_btn = QPushButton("Remove Selected")
        self.remove_point_btn.clicked.connect(self.remove_selected_waypoint)
        btn_layout.addWidget(self.remove_point_btn)
        
        self.clear_points_btn = QPushButton("Clear All")
        self.clear_points_btn.clicked.connect(self.clear_waypoints)
        btn_layout.addWidget(self.clear_points_btn)
        points_layout.addLayout(btn_layout)
        
        gen_control_layout.addWidget(points_group)
        
        # --- Discrete Date & Time Fields Group ---
        datetime_group = QGroupBox("Default Waypoint Timestamp")
        datetime_layout = QVBoxLayout(datetime_group)
        
        datetime_layout.addWidget(QLabel("Base timestamp for newly clicked points:"))
        
        dt_grid = QFormLayout()
        now_utc = datetime.utcnow()
        self.input_year = QLineEdit(str(now_utc.year))
        self.input_month = QLineEdit(f"{now_utc.month:02d}")
        self.input_day = QLineEdit(f"{now_utc.day:02d}")
        self.input_time = QLineEdit(now_utc.strftime("%H:%M:%S"))
        
        dt_grid.addRow("Year:", self.input_year)
        dt_grid.addRow("Month:", self.input_month)
        dt_grid.addRow("Day:", self.input_day)
        dt_grid.addRow("Time (HH:MM:SS):", self.input_time)

        # Connect signals so updates happen automatically when user types
        for field in [
            self.input_year,
            self.input_month,
            self.input_day,
            self.input_time,
        ]:
            field.textChanged.connect(self.update_time_ranges)

        # Initial update on creation
        self.update_time_ranges()
        
        datetime_layout.addLayout(dt_grid)
        gen_control_layout.addWidget(datetime_group)
        
        splitter.addWidget(gen_control_panel)
        
        gen_right_panel = QWidget()
        gen_right_layout = QVBoxLayout(gen_right_panel)
        
        self.tab2_canvas = MapCanvas(self)
        self.tab2_toolbar = NavigationToolbar2QT(self.tab2_canvas, self)
        self.tab2_canvas.mpl_connect('button_press_event', self.handle_tab2_map_click)
        
        gen_right_layout.addWidget(self.tab2_toolbar)
        gen_right_layout.addWidget(self.tab2_canvas)
        
        splitter.addWidget(gen_right_panel)
        splitter.setSizes([450, 950])
        
        self.tabs.insertTab(1, tab2, "Trajectory Start Points")

    def init_tab3_config(self):
        tab3 = QWidget()
        tab3_layout = QHBoxLayout(tab3)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        tab3_layout.addWidget(splitter)

        left_container = QWidget()
        left_layout = QVBoxLayout(left_container)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        scroll_content.setStyleSheet("QLineEdit { min-width: 250px; padding: 4px; }")
        scroll_layout = QVBoxLayout(scroll_content)

        # Output Folder & Spec File Name Group
        out_group = QGroupBox("Simulation Output Destination")
        out_form = QFormLayout(out_group)

        # Define the simulations directory
        sims_dir = Path("./simulations")
        sims_dir.mkdir(parents=True, exist_ok=True)

        # Regex pattern to match folders like run_001, run_002, etc.
        pattern = re.compile(r"^run_(\d+)$")
        max_num = 0

        # Scan existing folders to find the highest number
        for item in sims_dir.iterdir():
            if item.is_dir():
                match = pattern.match(item.name)
                if match:
                    num = int(match.group(1))
                    if num > max_num:
                        max_num = num

        # Increment for the next run (formats with a 3-digit zero-padded number, e.g., 001, 002)
        next_run_num = max_num + 1
        self.default_path = f"./simulations/run_{next_run_num:03d}"

        folder_layout = QHBoxLayout()
        self.input_sim_folder = QLineEdit(self.default_path)
        folder_btn = QPushButton("Browse...")
        folder_btn.clicked.connect(self.browse_sim_folder)
        folder_layout.addWidget(self.input_sim_folder)
        folder_layout.addWidget(folder_btn)

        self.input_spec_filename = QLineEdit("simulation_spec.toml")

        out_form.addRow("Simulation Folder:", folder_layout)
        out_form.addRow("Spec File Name:", self.input_spec_filename)
        scroll_layout.addWidget(out_group)
        
        # Mission Parameters Group
        mission_group = QGroupBox("Mission Parameters")
        mission_form = QFormLayout(mission_group)
        self.input_mission_name = QLineEdit("polar argo_deployment")
        self.input_description = QLineEdit("Polar Argo float deployment in Arctic")
        self.input_mission_type = QLineEdit("example Polar campaign test case")
        self.input_depth_ini = QLineEdit("5.00")
        self.input_runtime = QLineEdit("365")
        self.input_runtime.textChanged.connect(self.update_time_ranges)
        self.input_timedelta = QLineEdit("15")
        self.input_output_timedelta = QLineEdit("15")
        self.input_output_file = QLineEdit("argo_simulation.zarr")
        self.input_overwrite = QCheckBox()
        self.input_overwrite.setChecked(True)
        
        mission_form.addRow("Mission Name:", self.input_mission_name)
        mission_form.addRow("Description:", self.input_description)
        mission_form.addRow("Mission Type:", self.input_mission_type)
        mission_form.addRow("Initial Depths (single or comma-sep):", self.input_depth_ini)
        mission_form.addRow("Runtime (days):", self.input_runtime)
        mission_form.addRow("Timedelta (min):", self.input_timedelta)
        mission_form.addRow("Output Timedelta (min):", self.input_output_timedelta)
        mission_form.addRow("Output File:", self.input_output_file)
        mission_form.addRow("Overwrite:", self.input_overwrite)
        scroll_layout.addWidget(mission_group)
        
        # Environment Extent Group
        env_group = QGroupBox("Environment Extent")
        env_form = QFormLayout(env_group)
        self.input_lat_max = QLineEdit("90")
        self.input_lat_min = QLineEdit("60")
        self.input_lon_max = QLineEdit("180")
        self.input_lon_min = QLineEdit("-180")
        self.input_vert_max = QLineEdit("3000")
        self.input_time_start = QLineEdit("")
        self.input_time_end = QLineEdit("")
        
        env_form.addRow("Max Latitude:", self.input_lat_max)
        env_form.addRow("Min Latitude:", self.input_lat_min)
        env_form.addRow("Max Longitude:", self.input_lon_max)
        env_form.addRow("Min Longitude:", self.input_lon_min)
        env_form.addRow("Max Vertical:", self.input_vert_max)
        env_form.addRow("Coverage Start:", self.input_time_start)
        env_form.addRow("Coverage End:", self.input_time_end)
        scroll_layout.addWidget(env_group)
        
        # Sensors Group
        sensor_group = QGroupBox("Sensors (ADCP)")
        sensor_form = QFormLayout(sensor_group)
        self.input_u_source = QLineEdit("cmems_mod_glo_phy-cur_anfc_0.083deg_P1M-m")
        self.input_u_var = QLineEdit("uo")
        self.input_v_source = QLineEdit("cmems_mod_glo_phy-cur_anfc_0.083deg_P1M-m")
        self.input_v_var = QLineEdit("vo")
        self.input_depth_source = QLineEdit("cmems_mod_glo_phy_anfc_0.083deg_static")
        self.input_depth_var = QLineEdit("deptho")
        
        sensor_form.addRow("U-Velocity Source ID:", self.input_u_source)
        sensor_form.addRow("U-Velocity Variable:", self.input_u_var)
        sensor_form.addRow("V-Velocity Source ID:", self.input_v_source)
        sensor_form.addRow("V-Velocity Variable:", self.input_v_var)
        sensor_form.addRow("Depth Source ID:", self.input_depth_source)
        sensor_form.addRow("Depth Variable:", self.input_depth_var)
        scroll_layout.addWidget(sensor_group)
        
        # Kernel Parameters Group
        kernel_group = QGroupBox("Kernel Parameters")
        kernel_form = QFormLayout(kernel_group)
        self.input_mindepth = QLineEdit("1.0")
        self.input_driftdepth = QLineEdit("1000")
        self.input_maxdepth = QLineEdit("2000")
        self.input_v_speed = QLineEdit("0.10")
        self.input_cycletime = QLineEdit("864000")
        self.input_drifttime = QLineEdit("777600")
        self.input_kh_zonal = QLineEdit("100")
        self.input_kh_meridional = QLineEdit("100")
        self.input_dres = QLineEdit("0.0001")
        
        kernel_form.addRow("Min Depth (m):", self.input_mindepth)
        kernel_form.addRow("Drift Depth (m):", self.input_driftdepth)
        kernel_form.addRow("Max Depth (m):", self.input_maxdepth)
        kernel_form.addRow("Vertical Speed (m/s):", self.input_v_speed)
        kernel_form.addRow("Cycle Time (sec):", self.input_cycletime)
        kernel_form.addRow("Drift Time (sec):", self.input_drifttime)
        kernel_form.addRow("Kh Zonal (m²/s):", self.input_kh_zonal)
        kernel_form.addRow("Kh Meridional (m²/s):", self.input_kh_meridional)
        kernel_form.addRow("Dres:", self.input_dres)
        scroll_layout.addWidget(kernel_group)
        
        scroll.setWidget(scroll_content)
        left_layout.addWidget(scroll)

        # TOML Preview & Action Buttons
        toml_preview_group = QGroupBox("TOML Preview & Config Actions")
        toml_layout = QVBoxLayout(toml_preview_group)

        self.toml_editor = QTextEdit()
        self.toml_editor.setFixedHeight(120)
        self.toml_editor.setStyleSheet("font-family: Consolas; font-size: 9pt;")
        toml_layout.addWidget(self.toml_editor)

        btn_action_layout = QHBoxLayout()
        self.preview_toml_btn = QPushButton("Preview TOML")
        self.preview_toml_btn.clicked.connect(self.build_toml_string)
        btn_action_layout.addWidget(self.preview_toml_btn)

        self.run_sim_btn = QPushButton("Run Simulation in Folder")
        self.run_sim_btn.setStyleSheet("background-color: #2b7a78; color: white; font-weight: bold; padding: 8px;")
        self.run_sim_btn.clicked.connect(self.run_simulation_thread)
        btn_action_layout.addWidget(self.run_sim_btn)

        toml_layout.addLayout(btn_action_layout)
        left_layout.addWidget(toml_preview_group)

        splitter.addWidget(left_container)

        # Right Container: Real-time Simulation Log Panel & Animated Spinner Bar
        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        
        log_header_layout = QHBoxLayout()
        log_header_layout.addWidget(QLabel("<b>Simulation Progress Log</b>"))
        
        self.spinner_bar = QProgressBar()
        self.spinner_bar.setRange(0, 0)
        self.spinner_bar.hide()
        self.spinner_bar.setMaximumWidth(200)
        log_header_layout.addWidget(self.spinner_bar, alignment=Qt.AlignmentFlag.AlignRight)
        
        right_layout.addLayout(log_header_layout)

        self.sim_log_output = QTextEdit()
        self.sim_log_output.setReadOnly(True)
        self.sim_log_output.setStyleSheet("background-color: #1e1e1e; color: #d4d4d4; font-family: Consolas; font-size: 10pt;")
        right_layout.addWidget(self.sim_log_output)

        splitter.addWidget(right_container)
        splitter.setSizes([750, 650])
        
        self.tabs.addTab(tab3, "Simulation Configuration")

    def init_tab4_pipeline(self):
        tab4 = QWidget()
        tab4_layout = QHBoxLayout(tab4)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        tab4_layout.addWidget(splitter)

        left_container = QWidget()
        left_layout = QVBoxLayout(left_container)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        scroll_content.setStyleSheet("QLineEdit { min-width: 250px; padding: 4px; }")
        scroll_layout = QVBoxLayout(scroll_content)

        # Pipeline Spec File Output Destination
        spec_dest_group = QGroupBox("Pipeline Specification TOML Destination")
        spec_dest_form = QFormLayout(spec_dest_group)
        
        spec_file_layout = QHBoxLayout()
        self.input_pipeline_spec = QLineEdit(self.default_path + "/pipeline_mission_spec.toml")
        browse_spec_btn = QPushButton("Browse...")
        browse_spec_btn.clicked.connect(self.browse_pipeline_spec)
        spec_file_layout.addWidget(self.input_pipeline_spec)
        spec_file_layout.addWidget(browse_spec_btn)
        spec_dest_form.addRow("Pipeline Spec File:", spec_file_layout)
        scroll_layout.addWidget(spec_dest_group)

        # Pipeline Platform Parameters Group
        plat_group = QGroupBox("Pipeline Platform Parameters [specification.platform]")
        plat_form = QFormLayout(plat_group)
        self.input_pipe_plat_type = QLineEdit("argo")
        self.input_pipe_nmea = QCheckBox()
        self.input_pipe_nmea.setChecked(False)
        self.input_pipe_ascent = QLineEdit("0.05")
        self.input_pipe_descent = QLineEdit("-0.05")
        self.input_pipe_near_surface = QLineEdit("1")

        plat_form.addRow("Platform Type:", self.input_pipe_plat_type)
        plat_form.addRow("NMEA Coordinates:", self.input_pipe_nmea)
        plat_form.addRow("Ascent Threshold (m/s):", self.input_pipe_ascent)
        plat_form.addRow("Descent Threshold (m/s):", self.input_pipe_descent)
        plat_form.addRow("Near Surface Threshold:", self.input_pipe_near_surface)
        scroll_layout.addWidget(plat_group)

        # Trajectory Parameters Group
        traj_group = QGroupBox("Trajectory Specification [specification.trajectory]")
        traj_form = QFormLayout(traj_group)
        self.input_pipe_traj_path = QLineEdit(self.default_path + "/argo_simulation.zarr")
        self.input_pipe_traj_dim = QLineEdit("trajectory")

        traj_form.addRow("Trajectory Path:", self.input_pipe_traj_path)
        traj_form.addRow("Dimension:", self.input_pipe_traj_dim)
        scroll_layout.addWidget(traj_group)

        # Navigation Mapping Group
        nav_group = QGroupBox("Navigation Variable Mapping [specification.navigation]")
        nav_form = QFormLayout(nav_group)
        self.input_pipe_nav_lat = QLineEdit("lat")
        self.input_pipe_nav_lon = QLineEdit("lon")
        self.input_pipe_nav_depth = QLineEdit("z")
        self.input_pipe_nav_time = QLineEdit("time")

        nav_form.addRow("Latitude Variable:", self.input_pipe_nav_lat)
        nav_form.addRow("Longitude Variable:", self.input_pipe_nav_lon)
        nav_form.addRow("Depth Variable:", self.input_pipe_nav_depth)
        nav_form.addRow("Time Variable:", self.input_pipe_nav_time)
        scroll_layout.addWidget(nav_group)

        # Sensors (CTD) Parameters Group
        sensor_group = QGroupBox("CTD Sensors Specification [specification.sensors.ctd]")
        sensor_form = QFormLayout(sensor_group)
        
        # Conservative Temperature
        self.input_ctd_temp_source = QLineEdit("cmems_mod_glo_phy_my_0.083deg_P1D-m")
        self.input_ctd_temp_var = QLineEdit("thetao")
        self.input_ctd_temp_acc = QLineEdit("0.001")
        self.input_ctd_temp_res = QLineEdit("0.0001")
        self.input_ctd_temp_drift = QLineEdit("0.0002")
        self.input_ctd_temp_range = QLineEdit("-5, 42")
        self.input_ctd_temp_pct = QCheckBox()
        self.input_ctd_temp_noise = QLineEdit("0.0005")

        sensor_form.addRow("--- Conservative Temperature ---", QLabel(""))
        sensor_form.addRow("Temp Source ID:", self.input_ctd_temp_source)
        sensor_form.addRow("Temp Variable Name:", self.input_ctd_temp_var)
        sensor_form.addRow("Temp Accuracy:", self.input_ctd_temp_acc)
        sensor_form.addRow("Temp Resolution:", self.input_ctd_temp_res)
        sensor_form.addRow("Temp Drift per Month:", self.input_ctd_temp_drift)
        sensor_form.addRow("Temp Range [min, max]:", self.input_ctd_temp_range)
        sensor_form.addRow("Temp Percent Errors:", self.input_ctd_temp_pct)
        sensor_form.addRow("Temp Noise Std:", self.input_ctd_temp_noise)

        # Absolute Salinity
        self.input_ctd_sal_source = QLineEdit("cmems_mod_glo_phy_my_0.083deg_P1D-m")
        self.input_ctd_sal_var = QLineEdit("so")
        self.input_ctd_sal_acc = QLineEdit("0.005")
        self.input_ctd_sal_res = QLineEdit("0.0001")
        self.input_ctd_sal_drift = QLineEdit("0.0003")
        self.input_ctd_sal_range = QLineEdit("0, 42")
        self.input_ctd_sal_pct = QCheckBox()
        self.input_ctd_sal_noise = QLineEdit("0.0005")

        sensor_form.addRow("--- Absolute Salinity ---", QLabel(""))
        sensor_form.addRow("Salinity Source ID:", self.input_ctd_sal_source)
        sensor_form.addRow("Salinity Variable Name:", self.input_ctd_sal_var)
        sensor_form.addRow("Salinity Accuracy:", self.input_ctd_sal_acc)
        sensor_form.addRow("Salinity Resolution:", self.input_ctd_sal_res)
        sensor_form.addRow("Salinity Drift per Month:", self.input_ctd_sal_drift)
        sensor_form.addRow("Salinity Range [min, max]:", self.input_ctd_sal_range)
        sensor_form.addRow("Salinity Percent Errors:", self.input_ctd_sal_pct)
        sensor_form.addRow("Salinity Noise Std:", self.input_ctd_sal_noise)

        # Pressure
        self.input_ctd_pres_source = QLineEdit("")
        self.input_ctd_pres_var = QLineEdit("pressure")
        self.input_ctd_pres_acc = QLineEdit("-999.999")
        self.input_ctd_pres_res = QLineEdit("-999.999")
        self.input_ctd_pres_drift = QLineEdit("-999.999")
        self.input_ctd_pres_range = QLineEdit("-999.999, -999.999")
        self.input_ctd_pres_pct = QCheckBox()
        self.input_ctd_pres_noise = QLineEdit("-999.999")

        sensor_form.addRow("--- Pressure ---", QLabel(""))
        sensor_form.addRow("Pressure Source ID:", self.input_ctd_pres_source)
        sensor_form.addRow("Pressure Variable Name:", self.input_ctd_pres_var)
        sensor_form.addRow("Pressure Accuracy:", self.input_ctd_pres_acc)
        sensor_form.addRow("Pressure Resolution:", self.input_ctd_pres_res)
        sensor_form.addRow("Pressure Drift per Month:", self.input_ctd_pres_drift)
        sensor_form.addRow("Pressure Range [min, max]:", self.input_ctd_pres_range)
        sensor_form.addRow("Pressure Percent Errors:", self.input_ctd_pres_pct)
        sensor_form.addRow("Pressure Noise Std:", self.input_ctd_pres_noise)

        scroll_layout.addWidget(sensor_group)

        # Pipeline Execution Parameters Group
        pipe_group = QGroupBox("Mamma Mia Pipeline Execution Parameters")
        pipe_form = QFormLayout(pipe_group)

        self.input_pipe_mission_name = QLineEdit("Polar Argo Deployment")
        self.input_pipe_summary = QLineEdit("Virtual argo mission")
        self.input_pipe_obs_error = QCheckBox()
        self.input_pipe_obs_error.setChecked(True)
        self.input_pipe_timestep = QLineEdit("600")

        self.input_pipe_campaign_name = QLineEdit("Polar Argo mission")
        self.input_pipe_campaign_desc = QLineEdit("Argo float simulation")
        self.input_pipe_zarr = QLineEdit(self.default_path+"/argo_mammamia.zarr")

        pipe_form.addRow("Mission Name:", self.input_pipe_mission_name)
        pipe_form.addRow("Mission Summary:", self.input_pipe_summary)
        pipe_form.addRow("Apply Obs Error:", self.input_pipe_obs_error)
        pipe_form.addRow("Mission Time Step (s):", self.input_pipe_timestep)
        pipe_form.addRow("Campaign Name:", self.input_pipe_campaign_name)
        pipe_form.addRow("Campaign Description:", self.input_pipe_campaign_desc)
        pipe_form.addRow("Output Zarr Export:", self.input_pipe_zarr)

        scroll_layout.addWidget(pipe_group)
        scroll.setWidget(scroll_content)
        left_layout.addWidget(scroll)

        # TOML Preview & Run Action Buttons
        pipe_toml_preview_group = QGroupBox("Pipeline TOML Preview & Actions")
        pipe_toml_layout = QVBoxLayout(pipe_toml_preview_group)

        self.pipeline_toml_editor = QTextEdit()
        self.pipeline_toml_editor.setFixedHeight(120)
        self.pipeline_toml_editor.setStyleSheet("font-family: Consolas; font-size: 9pt;")
        pipe_toml_layout.addWidget(self.pipeline_toml_editor)

        btn_action_layout = QHBoxLayout()
        self.preview_pipeline_toml_btn = QPushButton("Preview Pipeline TOML")
        self.preview_pipeline_toml_btn.clicked.connect(self.build_pipeline_toml_string)
        btn_action_layout.addWidget(self.preview_pipeline_toml_btn)

        self.run_pipeline_btn = QPushButton("Run Mamma Mia Pipeline")
        self.run_pipeline_btn.setStyleSheet("background-color: #2b7a78; color: white; font-weight: bold; padding: 10px; font-size: 11pt;")
        self.run_pipeline_btn.clicked.connect(self.run_pipeline_thread)
        btn_action_layout.addWidget(self.run_pipeline_btn)

        pipe_toml_layout.addLayout(btn_action_layout)
        left_layout.addWidget(pipe_toml_preview_group)

        splitter.addWidget(left_container)

        # Right Container: Pipeline Log Panel & Spinner
        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)

        log_header_layout = QHBoxLayout()
        log_header_layout.addWidget(QLabel("<b>Pipeline Execution Log</b>"))

        self.pipeline_spinner_bar = QProgressBar()
        self.pipeline_spinner_bar.setRange(0, 0)
        self.pipeline_spinner_bar.hide()
        self.pipeline_spinner_bar.setMaximumWidth(200)
        log_header_layout.addWidget(self.pipeline_spinner_bar, alignment=Qt.AlignmentFlag.AlignRight)

        right_layout.addLayout(log_header_layout)

        self.pipeline_log_output = QTextEdit()
        self.pipeline_log_output.setReadOnly(True)
        self.pipeline_log_output.setStyleSheet("background-color: #1e1e1e; color: #d4d4d4; font-family: Consolas; font-size: 10pt;")
        right_layout.addWidget(self.pipeline_log_output)

        splitter.addWidget(right_container)
        splitter.setSizes([750, 650])

        self.tabs.addTab(tab4, "Mamma Mia Pipeline Execution")

    def update_time_ranges(self):
        try:
            # 1. Parse base start time from year, month, day, time inputs
            year = int(self.input_year.text() or 0)
            month = int(self.input_month.text() or 0)
            day = int(self.input_day.text() or 0)
            time_str = self.input_time.text()

            # Combine into a base datetime object
            # Format expected: YYYY-MM-DD HH:MM:SS or parsing time parts
            time_parts = [int(p) for p in time_str.split(":") if p.isdigit()]
            hour = time_parts[0] if len(time_parts) > 0 else 0
            minute = time_parts[1] if len(time_parts) > 1 else 0
            second = time_parts[2] if len(time_parts) > 2 else 0

            base_dt = datetime(year, month, day, hour, minute, second)

            # 2. Parse runtime (in days)
            runtime_days = int(self.input_runtime.text() or 0)

            # 3. Calculate start time: 1 month before the base start time
            start_dt = base_dt - relativedelta(months=1)

            # 4. Calculate end time: base start time + runtime (days) + 1 month after
            end_dt = base_dt + timedelta(days=runtime_days) + relativedelta(months=1)

            # 5. Update the QLineEdit widgets in ISO format (YYYY-MM-DDTHH:MM:SS)
            self.input_time_start.setText(start_dt.strftime("%Y-%m-%dT%H:%M:%S"))
            self.input_time_end.setText(end_dt.strftime("%Y-%m-%dT%H:%M:%S"))

        except (ValueError, IndexError):
            # Ignores temporary invalid inputs while typing (e.g. empty fields or incomplete dates)
            pass

    # Tab 1 Logic Methods
    def load_datatree(self):
        dir_name = QFileDialog.getExistingDirectory(self, "Select Campaign.zarr Directory", "")
        if dir_name:
            try:
                self.dtree = xr.open_datatree(dir_name, engine="zarr")
                self.mission_combo.clear()
                valid_missions = [name for name, node in self.dtree.children.items() if 'payload' in node.children]
                if valid_missions:
                    self.mission_combo.addItems(valid_missions)
                    self.log_output.append(f"Loaded DataTree successfully.\nFound mission nodes with payload: {valid_missions}")
                else:
                    self.log_output.append("DataTree opened, but no mission nodes containing a 'payload' node were found.")
            except Exception as e:
                self.log_output.append(f"Error reading DataTree store: {str(e)}")

    def update_sensor_list(self):
        self.sensor_combo.clear()
        mission_name = self.mission_combo.currentText()
        if not mission_name or self.dtree is None:
            return
        try:
            sensors = list(self.dtree[mission_name]['payload'].children.keys())
            if sensors:
                self.sensor_combo.addItems(sensors)
                self.log_output.append(f"Mission '{mission_name}' payload sensors found: {sensors}")
            else:
                self.log_output.append(f"No sensor nodes found under payload for mission '{mission_name}'.")
        except Exception as e:
            self.log_output.append(f"Error loading sensors for mission '{mission_name}': {str(e)}")

    def update_parameter_list(self):
        self.param_combo.clear()
        mission_name = self.mission_combo.currentText()
        sensor_name = self.sensor_combo.currentText()
        if not mission_name or not sensor_name or self.dtree is None:
            return
        try:
            sensor_ds = self.dtree[mission_name]['payload'][sensor_name].ds
            if 'latitude' in sensor_ds and 'longitude' in sensor_ds:
                variables = list(sensor_ds.data_vars.keys())
                if variables:
                    self.param_combo.addItems([str(v) for v in variables])
                    self.log_output.append(f"Sensor '{sensor_name}' parameters found: {variables}")
                else:
                    self.log_output.append(f"Sensor dataset '{sensor_name}' contains no data variables.")
            else:
                self.log_output.append(f"Warning: Sensor dataset '{sensor_name}' is missing 'latitude' or 'longitude' arrays.")
        except Exception as e:
            self.log_output.append(f"Error loading parameters for sensor '{sensor_name}': {str(e)}")

    def plot_sensor_parameter(self):
        if self.dtree is None:
            self.log_output.append("No DataTree is currently loaded.")
            return
        mission_name = self.mission_combo.currentText()
        sensor_name = self.sensor_combo.currentText()
        param_name = self.param_combo.currentText()
        if not mission_name or not sensor_name or not param_name:
            self.log_output.append("Please select a mission, sensor, and parameter.")
            return
        try:
            sensor_ds = self.dtree[mission_name]['payload'][sensor_name].ds
            lats = sensor_ds['latitude'].values
            lons = sensor_ds['longitude'].values
            values = sensor_ds[param_name].values
            
            sc = self.canvas.axes.scatter(
                lons, lats, c=values, cmap='viridis', s=15, 
                transform=ccrs.PlateCarree(), label=f'{mission_name} / {sensor_name}: {param_name}'
            )
            self.plotted_collections.append(sc)
            self.cbar_canvas.axes.clear()
            self.cbar_canvas.axes.set_visible(True)
            cb = self.cbar_canvas.fig.colorbar(sc, cax=self.cbar_canvas.axes, orientation='horizontal')
            cb.set_label(param_name, fontsize=9)
            cb.ax.tick_params(labelsize=8)
            self.cbar_canvas.fig.tight_layout()
            self.cbar_canvas.draw()
            self.canvas.axes.legend(loc='upper right', fontsize='small')
            self.canvas.draw()
            self.log_output.append(f"Added {len(lats)} points for '{param_name}' from sensor '{sensor_name}' ({mission_name}) to map.")
        except Exception as e:
            self.log_output.append(f"Error plotting parameter '{param_name}': {str(e)}")

    def clear_map(self):
        try:
            self.canvas.axes.clear()
            self.canvas.init_map()
            self.canvas.draw()
            self.plotted_collections.clear()
            self.cbar_canvas.axes.clear()
            self.cbar_canvas.axes.set_visible(False)
            self.cbar_canvas.draw()
            self.log_output.append("Cleared map canvas, active data collections, and colorbar legend.")
        except Exception as e:
            self.log_output.append(f"Error clearing map: {str(e)}")

    # Tab 2 Logic Methods
    def handle_tab2_map_click(self, event):
        # Ignore clicks if the zoom or pan toolbar tool is currently active
        if self.tab2_toolbar.mode != "":
            return
        
        if event.xdata is not None and event.ydata is not None:
            target_crs = ccrs.PlateCarree()
            transformed_coords = target_crs.transform_point(event.xdata, event.ydata, self.tab2_canvas.axes.projection)
            lon, lat = transformed_coords[0], transformed_coords[1]
            if 60 <= lat <= 90:
                year = self.input_year.text().strip()
                month = self.input_month.text().strip()
                day = self.input_day.text().strip()
                t_str = self.input_time.text().strip()
                dt_str = f"{year}-{month}-{day} {t_str}"
                row_position = self.points_table.rowCount()
                self.points_table.insertRow(row_position)
                self.points_table.setItem(row_position, 0, QTableWidgetItem(f"{lat:.4f}"))
                self.points_table.setItem(row_position, 1, QTableWidgetItem(f"{lon:.4f}"))
                self.points_table.setItem(row_position, 2, QTableWidgetItem(dt_str))
                self.tab2_canvas.axes.plot(lon, lat, marker='*', color='crimson', markersize=12, transform=ccrs.PlateCarree())
                self.tab2_canvas.draw()

    def remove_selected_waypoint(self):
        selected_rows = self.points_table.selectionModel().selectedRows()
        if not selected_rows:
            return
        for index in sorted(selected_rows, reverse=True):
            self.points_table.removeRow(index.row())
        self.redraw_tab2_waypoints()

    def clear_waypoints(self):
        self.points_table.setRowCount(0)
        self.tab2_canvas.axes.clear()
        self.tab2_canvas.init_map()
        self.tab2_canvas.draw()

    def redraw_tab2_waypoints(self):
        self.tab2_canvas.axes.clear()
        self.tab2_canvas.init_map()
        lats, lons = [], []
        for row in range(self.points_table.rowCount()):
            lat = float(self.points_table.item(row, 0).text())
            lon = float(self.points_table.item(row, 1).text())
            lats.append(lat)
            lons.append(lon)
            self.tab2_canvas.axes.plot(lon, lat, marker='*', color='crimson', markersize=12, transform=ccrs.PlateCarree())
        if lats and lons:
            self.tab2_canvas.axes.plot(lons, lats, color='orangered', linewidth=1.5, linestyle='--', transform=ccrs.PlateCarree())
        self.tab2_canvas.draw()

    # Tab 3 Logic & Simulation Methods
    def browse_sim_folder(self):
        dir_name = QFileDialog.getExistingDirectory(self, "Select Simulation Output Directory", "")
        if dir_name:
            self.input_sim_folder.setText(dir_name)

    def build_toml_string(self):
        row_count = self.points_table.rowCount()
        if row_count == 0:
            QMessageBox.warning(self, "No Waypoints", "Please add at least one waypoint in the 'Trajectory Waypoints' tab first.")
            return None

        raw_depth_text = self.input_depth_ini.text().strip()
        try:
            depth_parts = [float(x.strip()) for x in raw_depth_text.split(",") if x.strip()]
        except ValueError:
            QMessageBox.warning(self, "Invalid Depth", "Please ensure initial depths are valid numbers separated by commas.")
            return None
            
        if not depth_parts:
            QMessageBox.warning(self, "Invalid Depth", "Please specify at least one initial depth value.")
            return None
            
        if len(depth_parts) == 1:
            depth_ini_list = [depth_parts[0]] * row_count
        elif len(depth_parts) == row_count:
            depth_ini_list = depth_parts
        else:
            QMessageBox.warning(self, "Depth Count Mismatch", f"Initial depths count ({len(depth_parts)}) does not match waypoint count ({row_count}).")
            return None

        lats, lons, datetimes = [], [], []
        for row in range(row_count):
            lats.append(float(self.points_table.item(row, 0).text()))
            lons.append(float(self.points_table.item(row, 1).text()))
            dt_raw = self.points_table.item(row, 2).text()
            dt_formatted = dt_raw.replace(" ", "T") + "Z" if not dt_raw.endswith("Z") else dt_raw
            datetimes.append(dt_formatted)

        sim_folder = self.input_sim_folder.text().strip()
        raw_output_file = self.input_output_file.text().strip()
        output_file_path = str(Path(sim_folder) / raw_output_file)

        toml_content = f"""[specification.mission_parameters]
mission_name = "{self.input_mission_name.text()}"
description = "{self.input_description.text()}"
mission_type = "{self.input_mission_type.text()}"
datetime_start = {datetimes}
lat_ini = {lats}
lon_ini = {lons}
depth_ini = {depth_ini_list}
runtime = {self.input_runtime.text()}
timedelta = {self.input_timedelta.text()}
output_timedelta = {self.input_output_timedelta.text()}
output_file = "{output_file_path}"
overwrite = {str(self.input_overwrite.isChecked()).lower()}

[specification.environment.extent]
geospatial_lat_max = {self.input_lat_max.text()}
geospatial_lat_min = {self.input_lat_min.text()}
geospatial_lon_max = {self.input_lon_max.text()}
geospatial_lon_min = {self.input_lon_min.text()}
geospatial_vertical_max = {self.input_vert_max.text()}
time_coverage_start = "{self.input_time_start.text()}"
time_coverage_end = "{self.input_time_end.text()}"

[specification.sensors.adcp.u_velocity]
source_id = "{self.input_u_source.text()}"
variable_name = "{self.input_u_var.text()}"

[specification.sensors.adcp.v_velocity]
source_id = "{self.input_v_source.text()}"
variable_name = "{self.input_v_var.text()}"

[specification.sensors.echosounder.bathy]
source_id = "{self.input_depth_source.text()}"
variable_name = "{self.input_depth_var.text()}"

[specification.kernel_parameters]
mindepth = {self.input_mindepth.text()}
driftdepth = {self.input_driftdepth.text()}
maxdepth = {self.input_maxdepth.text()}
vertical_speed = {self.input_v_speed.text()}
cycletime = {self.input_cycletime.text()}
drifttime = {self.input_drifttime.text()}
Kh_zonal = {self.input_kh_zonal.text()}
Kh_meridional = {self.input_kh_meridional.text()}
dres = {self.input_dres.text()}
"""
        self.toml_editor.setPlainText(toml_content)
        return toml_content

    def run_simulation_thread(self):
        output_dir = self.input_sim_folder.text().strip()
        spec_filename = self.input_spec_filename.text().strip()

        if not output_dir:
            QMessageBox.warning(self, "Missing Folder", "Please specify a simulation folder path.")
            return
        if not spec_filename:
            QMessageBox.warning(self, "Missing Filename", "Please specify a spec file name.")
            return

        toml_content = self.build_toml_string()
        if not toml_content:
            return

        self.run_sim_btn.setEnabled(False)
        self.spinner_bar.show()
        
        self.sim_log_output.clear()
        self.sim_log_output.append("=" * 55)
        self.sim_log_output.append(f"[{datetime.now().strftime('%H:%M:%S')}] Launching simulation background worker...")

        self.sim_thread = SimulationWorker(output_dir, spec_filename, toml_content)
        self.sim_thread.log_signal.connect(self.append_sim_log)
        self.sim_thread.finished_signal.connect(self.on_simulation_finished)
        self.sim_thread.start()

    def append_sim_log(self, message):
        timestamped = f"[{datetime.now().strftime('%H:%M:%S')}] {message}"
        self.sim_log_output.append(timestamped)
        self.sim_log_output.verticalScrollBar().setValue(
            self.sim_log_output.verticalScrollBar().maximum()
        )

    def on_simulation_finished(self, success, summary_msg):
        self.run_sim_btn.setEnabled(True)
        self.spinner_bar.hide()
        
        if success:
            QMessageBox.information(self, "Simulation Success", summary_msg)
        else:
            QMessageBox.critical(self, "Simulation Error", f"Simulation failed:\n{summary_msg}")

    # Tab 4 Pipeline Methods
    def browse_pipeline_spec(self):
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Pipeline Specification TOML", self.default_path+"/pipeline_mission_spec.toml", "TOML Files (*.toml)")
        if file_path:
            self.input_pipeline_spec.setText(file_path)

    def build_pipeline_toml_string(self):
        toml_content = f"""[specification]
# This is an example specification file for a MAMMA MIA mission
# The following sections are required:
    # navigation: this tells MAMMA MIA the variable names of lat,lon depth etc
    # platform: this holds platform specific attributes such as ascent and descent
    # thresholds to determine if a platform is diving or surfacing etc.
    # trajectory: path of the trajectory file (can be csv, netcdf or zarr)
    # sensors.sensor_name.variable: one of these is required for each variable
    # being measured, it contains information on the source and variable name to use.
    # The parameters of applying observation errors are also specified here.

[specification.platform]
type = "{self.input_pipe_plat_type.text().strip()}"
NMEA_coordinates = {str(self.input_pipe_nmea.isChecked()).lower()}
ascent_thresh = {self.input_pipe_ascent.text().strip()}  # m/s
descent_thresh = {self.input_pipe_descent.text().strip()}  # m/s
near_surface_thresh = {self.input_pipe_near_surface.text().strip()}

[specification.trajectory]
path = "{self.input_pipe_traj_path.text().strip()}"
dimension = "{self.input_pipe_traj_dim.text().strip()}"

[specification.navigation]
latitude = "{self.input_pipe_nav_lat.text().strip()}"
longitude = "{self.input_pipe_nav_lon.text().strip()}"
depth = "{self.input_pipe_nav_depth.text().strip()}"
time = "{self.input_pipe_nav_time.text().strip()}"

[specification.sensors.ctd.conservative_temperature]
source_id = "{self.input_ctd_temp_source.text().strip()}"
variable_name = "{self.input_ctd_temp_var.text().strip()}"
accuracy = {self.input_ctd_temp_acc.text().strip()}
resolution = {self.input_ctd_temp_res.text().strip()}
drift_per_month = {self.input_ctd_temp_drift.text().strip()}
range = [{self.input_ctd_temp_range.text().strip()}]
percent_errors = {str(self.input_ctd_temp_pct.isChecked()).lower()}
noise_std = {self.input_ctd_temp_noise.text().strip()}

[specification.sensors.ctd.absolute_salinity]
source_id = "{self.input_ctd_sal_source.text().strip()}"
variable_name = "{self.input_ctd_sal_var.text().strip()}"
accuracy = {self.input_ctd_sal_acc.text().strip()}
resolution = {self.input_ctd_sal_res.text().strip()}
drift_per_month = {self.input_ctd_sal_drift.text().strip()}
range = [{self.input_ctd_sal_range.text().strip()}]
percent_errors = {str(self.input_ctd_sal_pct.isChecked()).lower()}
noise_std = {self.input_ctd_sal_noise.text().strip()}

[specification.sensors.ctd.pressure]
source_id = "{self.input_ctd_pres_source.text().strip()}"
variable_name = "{self.input_ctd_pres_var.text().strip()}"
accuracy = {self.input_ctd_pres_acc.text().strip()}
resolution = {self.input_ctd_pres_res.text().strip()}
drift_per_month = {self.input_ctd_pres_drift.text().strip()}
range = [{self.input_ctd_pres_range.text().strip()}]
percent_errors = {str(self.input_ctd_pres_pct.isChecked()).lower()}
noise_std = {self.input_ctd_pres_noise.text().strip()}
"""
        self.pipeline_toml_editor.setPlainText(toml_content)
        return toml_content

    def run_pipeline_thread(self):
        spec_file = self.input_pipeline_spec.text().strip()
        if not spec_file:
            QMessageBox.warning(self, "Missing Spec File", "Please select a valid specification TOML path.")
            return

        try:
            timestep = int(self.input_pipe_timestep.text().strip())
        except ValueError:
            QMessageBox.warning(self, "Invalid Time Step", "Mission time step must be an integer value in seconds.")
            return

        pipeline_toml_content = self.build_pipeline_toml_string()
        if not pipeline_toml_content:
            return

        config_dict = {
            "spec_file": spec_file,
            "mission_name": self.input_pipe_mission_name.text().strip(),
            "summary": self.input_pipe_summary.text().strip(),
            "apply_obs_error": self.input_pipe_obs_error.isChecked(),
            "mission_time_step": timestep,
            "campaign_name": self.input_pipe_campaign_name.text().strip(),
            "description": self.input_pipe_campaign_desc.text().strip(),
            "output_zarr": self.input_pipe_zarr.text().strip()
        }

        self.run_pipeline_btn.setEnabled(False)
        self.pipeline_spinner_bar.show()
        self.pipeline_log_output.clear()
        self.pipeline_log_output.append("=" * 55)
        self.pipeline_log_output.append(f"[{datetime.now().strftime('%H:%M:%S')}] Launching Mamma Mia pipeline background worker...")

        self.pipeline_thread = PipelineWorker(config_dict, pipeline_toml_content)
        self.pipeline_thread.log_signal.connect(self.append_pipeline_log)
        self.pipeline_thread.finished_signal.connect(self.on_pipeline_finished)
        self.pipeline_thread.start()

    def append_pipeline_log(self, message):
        timestamped = f"[{datetime.now().strftime('%H:%M:%S')}] {message}"
        self.pipeline_log_output.append(timestamped)
        self.pipeline_log_output.verticalScrollBar().setValue(
            self.pipeline_log_output.verticalScrollBar().maximum()
        )

    def on_pipeline_finished(self, success, summary_msg):
        self.run_pipeline_btn.setEnabled(True)
        self.pipeline_spinner_bar.hide()
        if success:
            QMessageBox.information(self, "Pipeline Success", summary_msg)
        else:
            QMessageBox.critical(self, "Pipeline Error", f"Pipeline execution failed:\n{summary_msg}")

def main():
    app = QApplication(sys.argv)
    app_icon = QIcon("docs/images/mammamia_logo.png")
    app.setWindowIcon(app_icon)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == '__main__':
    main()

