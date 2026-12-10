import sys
import re
from pathlib import Path
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import xarray as xr

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTextEdit, QSplitter, QFrame,
    QFileDialog, QComboBox, QGroupBox, QTabWidget,
    QTableWidget, QTableWidgetItem, QMessageBox, QHeaderView,
    QLineEdit, QCheckBox, QScrollArea, QFormLayout, QProgressBar,
    QStatusBar, QGridLayout, QToolButton
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor

import matplotlib
matplotlib.use('QtAgg')
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from matplotlib.figure import Figure
import cartopy.crs as ccrs
import cartopy.feature as cfeature

import math
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize, QTimer

# Attempt to import mamma_mia modules gracefully
try:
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
except ImportError:
    pab = None
    create_trajectory = None


# ==============================================================================
# MODERN OCEANIC DARK STYLESHEET (QSS) — LARGER READABLE FONT SCALE
# ==============================================================================
MODERN_QSS = """
QMainWindow, QWidget {
    background-color: #0F172A;
    color: #F8FAFC;
    font-family: 'Segoe UI', 'Inter', 'Helvetica Neue', Arial, sans-serif;
    font-size: 14pt;
}

/* Main Navigation Tabs */
QTabWidget#MainTabs::pane {
    border: 1px solid #1E293B;
    background-color: #0F172A;
    border-radius: 8px;
}

QTabWidget#MainTabs > QTabBar::tab {
    background-color: #1E293B;
    color: #94A3B8;
    padding: 13px 24px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
    font-size: 14pt;
}

QTabWidget#MainTabs > QTabBar::tab:selected {
    background-color: #0F172A;
    color: #2DD4BF;
    border-top: 3px solid #14B8A6;
    border-left: 1px solid #1E293B;
    border-right: 1px solid #1E293B;
}

QTabWidget#MainTabs > QTabBar::tab:hover:!selected {
    background-color: #263349;
    color: #E2E8F0;
}

/* Inner Sub-Tabs */
QTabWidget#SubTabs::pane {
    border: 1px solid #334155;
    background-color: #162032;
    border-radius: 8px;
}

QTabWidget#SubTabs > QTabBar::tab {
    background-color: #1E293B;
    color: #94A3B8;
    padding: 10px 16px;
    margin-right: 3px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-size: 10.5pt;
}

QTabWidget#SubTabs > QTabBar::tab:selected {
    background-color: #162032;
    color: #38BDF8;
    border-bottom: 2px solid #38BDF8;
    font-weight: bold;
}

/* Group Boxes & Cards */
QGroupBox {
    background-color: #162032;
    border: 1px solid #334155;
    border-radius: 8px;
    margin-top: 16px;
    padding: 16px 14px 14px 14px;
    font-weight: 600;
    font-size: 14pt;
    color: #E2E8F0;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 8px;
    color: #38BDF8;
    background-color: #162032;
    font-size: 14pt;
}

QFrame#StepCard {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 10px;
}

QFrame#StepCard:hover {
    border: 1px solid #14B8A6;
    background-color: #233044;
}

/* Inputs & Dropdowns */
QLineEdit, QComboBox {
    background-color: #0F172A;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 7px 10px;
    color: #F8FAFC;
    font-size: 14pt;
    selection-background-color: #14B8A6;
}

QLineEdit:focus, QComboBox:focus {
    border: 1px solid #2DD4BF;
    background-color: #131C31;
}

QLineEdit:read-only {
    background-color: #162032;
    color: #94A3B8;
}

QComboBox::drop-down {
    border: none;
    width: 26px;
}

QComboBox QAbstractItemView {
    background-color: #1E293B;
    color: #F8FAFC;
    font-size: 14pt;
    selection-background-color: #14B8A6;
    border: 1px solid #334155;
}

/* Checkboxes */
QCheckBox {
    spacing: 8px;
    color: #E2E8F0;
    font-size: 14pt;
}

QCheckBox::indicator {
    width: 19px;
    height: 19px;
    border-radius: 4px;
    border: 1px solid #475569;
    background-color: #0F172A;
}

QCheckBox::indicator:checked {
    background-color: #14B8A6;
    border: 1px solid #14B8A6;
}

/* Buttons */
QPushButton {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 9px 16px;
    font-weight: 600;
    font-size: 14pt;
}

QPushButton:hover {
    background-color: #334155;
    border-color: #475569;
}

QPushButton:pressed {
    background-color: #0F172A;
}

QPushButton:disabled {
    background-color: #162032;
    color: #475569;
    border-color: #1E293B;
}

QPushButton#PrimaryBtn {
    background-color: #0D9488;
    color: #FFFFFF;
    border: 1px solid #14B8A6;
    padding: 10px 18px;
    font-size: 11.5pt;
}

QPushButton#PrimaryBtn:hover {
    background-color: #14B8A6;
}

QPushButton#PrimaryBtn:disabled {
    background-color: #134E4A;
    color: #64748B;
    border-color: #134E4A;
}

QPushButton#DangerBtn {
    background-color: #3F1D24;
    color: #FDA4AF;
    border: 1px solid #881337;
}

QPushButton#DangerBtn:hover {
    background-color: #881337;
    color: #FFFFFF;
}

/* Tables */
QTableWidget {
    background-color: #0F172A;
    alternate-background-color: #162032;
    gridline-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 6px;
    color: #F8FAFC;
    font-size: 14pt;
}

QHeaderView::section {
    background-color: #1E293B;
    color: #38BDF8;
    padding: 8px;
    border: none;
    border-right: 1px solid #334155;
    border-bottom: 1px solid #334155;
    font-weight: bold;
    font-size: 14pt;
}

QTableWidget::item:selected {
    background-color: #0F766E;
    color: #FFFFFF;
}

/* Text Edits & Terminals */
QTextEdit {
    background-color: #0B1120;
    border: 1px solid #334155;
    border-radius: 6px;
    color: #E2E8F0;
    padding: 8px;
    font-size: 14pt;
}

QTextEdit#TerminalLog {
    background-color: #090D16;
    color: #CBD5E1;
    font-family: 'Cascadia Code', 'Consolas', 'Courier New', monospace;
    font-size: 10.5pt;
    border: 1px solid #1E293B;
}

/* Scrollbars & Splitters */
QScrollArea {
    border: none;
    background-color: transparent;
}

QScrollBar:vertical {
    background: #0F172A;
    width: 11px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #334155;
    min-height: 24px;
    border-radius: 5px;
}

QScrollBar::handle:vertical:hover {
    background: #475569;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QSplitter::handle {
    background-color: #1E293B;
    width: 3px;
}

QSplitter::handle:hover {
    background-color: #14B8A6;
}

/* Progress & Status Bar */
QProgressBar {
    border: 1px solid #334155;
    border-radius: 5px;
    background-color: #0F172A;
    text-align: center;
    height: 16px;
    font-size: 10pt;
}

QProgressBar::chunk {
    background-color: #14B8A6;
    border-radius: 4px;
}

QStatusBar {
    background-color: #090D16;
    color: #CBD5E1;
    border-top: 1px solid #1E293B;
    font-size: 10.5pt;
}
"""


# ==============================================================================
# WORKER THREADS
# ==============================================================================
class StreamRedirector:
    """Redirects writes to stdout/stderr and emits them via a PyQt signal."""
    def __init__(self, signal):
        self.signal = signal

    def write(self, text):
        if text.strip():
            self.signal.emit(text.strip())

    def flush(self):
        pass


class SimulationWorker(QThread):
    """Background worker thread to run the simulation without locking the GUI."""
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
            self.log_signal.emit(f"[INFO] Creating target directory: {out_path.resolve()}")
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
                self.finished_signal.emit(True, f"Simulation complete! Outputs saved in:\n{out_path.resolve()}")
            else:
                import time
                for step in range(1, 4):
                    time.sleep(0.7)
                    print(f"[PROGRESS] Step {step}/3: Processing particle advection loop...")
                self.log_signal.emit(f"[SUCCESS] (Mock Mode) Simulation complete. Results stored in {out_path.name}")
                self.finished_signal.emit(True, f"Mock simulation complete in:\n{out_path.resolve()}")

        except Exception as e:
            err_msg = str(e)
            self.log_signal.emit(f"[ERROR] Simulation failed: {err_msg}")
            self.finished_signal.emit(False, err_msg)
        finally:
            sys.stdout = original_stdout
            sys.stderr = original_stderr


class PipelineWorker(QThread):
    """Background worker thread to run the full mamma_mia pipeline."""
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

            if create_trajectory is not None:
                self.log_signal.emit("[INFO] Step 1/7: Creating trajectories from spec...")
                trajectories = create_trajectory(spec_file=str(spec_file))

                self.log_signal.emit("[INFO] Step 2/7: Creating platform...")
                platform = create_platform(spec_file=str(spec_file))

                self.log_signal.emit("[INFO] Step 3/7: Initializing mission...")
                missions = create_mission(
                    platform=platform,
                    trajectory=trajectories,
                    mission_name=self.config["mission_name"],
                    summary=self.config["summary"],
                    apply_obs_error=self.config["apply_obs_error"],
                    mission_time_step=self.config["mission_time_step"]
                )

                self.log_signal.emit("[INFO] Step 4/7: Fetching ocean data...")
                missions = get_data(mission=missions)

                self.log_signal.emit("[INFO] Step 5/7: Creating interpolators...")
                interpolators = create_interpolator(mission=missions)

                self.log_signal.emit("[INFO] Step 6/7: Flying missions (advection & sensor simulation)...")
                missions = fly(mission=missions, interpolators=interpolators)

                self.log_signal.emit("[INFO] Step 7/7: Creating campaign and exporting to Zarr...")
                campaign = create_campaign(
                    campaign_name=self.config["campaign_name"],
                    description=self.config["description"],
                )
                campaign = add_mission(campaign=campaign, mission=missions)

                output_zarr = self.config["output_zarr"]
                campaign.to_zarr(output_zarr, "w", consolidated=False)

                self.log_signal.emit(f"[SUCCESS] Pipeline executed successfully! Campaign exported to {output_zarr}")
                self.finished_signal.emit(True, f"Pipeline complete! Output stored at:\n{output_zarr}")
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
                    time.sleep(0.5)
                    print(f"[PROGRESS] Step {i}/7: {step_desc}")
                self.log_signal.emit("[SUCCESS] (Mock Mode) Pipeline executed successfully!")
                self.finished_signal.emit(True, f"Mock pipeline complete! Output stored at:\n{self.config['output_zarr']}")

        except Exception as e:
            err_msg = str(e)
            self.log_signal.emit(f"[ERROR] Pipeline execution failed: {err_msg}")
            self.finished_signal.emit(False, err_msg)
        finally:
            sys.stdout = original_stdout
            sys.stderr = original_stderr


# ==============================================================================
# DARK-STYLED MATPLOTLIB / CARTOPY CANVASES
# ==============================================================================
class MapCanvas(FigureCanvas):
    """Dark-themed Matplotlib canvas configured for Cartopy North Polar Stereo."""
    def __init__(self, parent=None, width=5, height=5, dpi=100):
        self.proj = ccrs.NorthPolarStereo(central_longitude=0.0)
        self.fig = Figure(figsize=(width, height), dpi=dpi, facecolor='#0F172A')
        self.axes = self.fig.add_subplot(111, projection=self.proj)
        super().__init__(self.fig)
        self.setParent(parent)
        self.fig.subplots_adjust(left=0.02, right=0.98, top=0.98, bottom=0.02)
        self.init_map()

    def init_map(self):
        self.axes.set_facecolor('#0B192C')
        self.axes.set_extent([-180, 180, 60, 90], crs=ccrs.PlateCarree())
        self.axes.add_feature(cfeature.LAND, facecolor='#1E293B', zorder=1)
        self.axes.add_feature(cfeature.OCEAN, facecolor='#0B192C', zorder=0)
        self.axes.add_feature(cfeature.COASTLINE, linewidth=0.9, edgecolor='#64748B', zorder=2)
        self.axes.gridlines(draw_labels=False, linestyle='--', color='#334155', alpha=0.75)


class ColorbarCanvas(FigureCanvas):
    """Dark-themed compact canvas for rendering the colorbar legend."""
    def __init__(self, parent=None, width=4, height=0.9, dpi=100):
        self.fig = Figure(figsize=(width, height), dpi=dpi, facecolor='#162032')
        self.axes = self.fig.add_axes([0.1, 0.52, 0.8, 0.25])
        super().__init__(self.fig)
        self.setParent(parent)
        self.axes.set_visible(False)


# ==============================================================================
# MAIN APPLICATION WINDOW
# ==============================================================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Mamma Mia Toolbox — Ocean Simulation & Payload Suite")
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(int(screen.width() * 0.95), int(screen.height() * 0.9))
        self.dtree = None
        self.plotted_collections = []
        self._release_artists = []   # scatter + labels for release points
        self._press_pos = None       # pixel pos of a click made while zoom/pan is active
        self.sim_thread = None
        self.pipeline_thread = None

        self.default_path = self._detect_next_run_dir()

        self.tabs = QTabWidget()
        self.tabs.setObjectName("MainTabs")
        self.setCentralWidget(self.tabs)

        # Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_points_lbl = QLabel("Release Points: 0")
        self.status_run_dir_lbl = QLabel(f"Workspace: {self.default_path}")
        self.status_bar.addPermanentWidget(self.status_points_lbl)
        self.status_bar.addPermanentWidget(QLabel("  |  "))
        self.status_bar.addPermanentWidget(self.status_run_dir_lbl)
        self.status_bar.showMessage("Ready. Select a workflow step or click the Arctic map to place release points.")

        # Build Tabs in Logical Workflow Order
        self.init_tab_welcome()        # Index 0: Overview & Quick Launch
        self.init_tab_release_pts()    # Index 1: Step 1 - Release Points
        self.init_tab_sim_config()     # Index 2: Step 2 - Simulation Configuration
        self.init_tab_pipeline()       # Index 3: Step 3 - Pipeline Execution
        self.init_tab_viewer()         # Index 4: Step 4 - Payload Sensor Viewer

        self.tabs.setCurrentIndex(0)

    def _detect_next_run_dir(self) -> str:
        sims_dir = Path("./workspace")
        sims_dir.mkdir(parents=True, exist_ok=True)
        pattern = re.compile(r"^run_(\d+)$")
        max_num = 0
        for item in sims_dir.iterdir():
            if item.is_dir():
                match = pattern.match(item.name)
                if match:
                    max_num = max(max_num, int(match.group(1)))
        return f"./workspace/run_{max_num + 1:03d}"

    def _tint_icon(self, icon: QIcon, hex_color: str) -> QIcon:
        """Recolors a QIcon's non-transparent pixels so dark Matplotlib icons show clearly on dark UI."""
        if icon.isNull():
            return icon
        tinted = QIcon()
        for size in icon.availableSizes() or [QSize(24, 24)]:
            pm = icon.pixmap(size)
            if pm.isNull():
                continue
            colored = QPixmap(pm.size())
            colored.fill(Qt.GlobalColor.transparent)
            painter = QPainter(colored)
            painter.drawPixmap(0, 0, pm)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            painter.fillRect(colored.rect(), QColor(hex_color))
            painter.end()
            tinted.addPixmap(colored)
        return tinted

    def _style_mpl_toolbar(self, toolbar: NavigationToolbar2QT):
        toolbar.setIconSize(QSize(22, 22))
        toolbar.setStyleSheet("""
            QToolBar {
                background-color: #1E293B;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 4px 6px;
                spacing: 4px;
            }
            QToolButton {
                background-color: #263349;
                color: #F8FAFC;
                border: 1px solid #334155;
                border-radius: 5px;
                padding: 4px;
            }
            QToolButton:hover {
                background-color: #334155;
                border-color: #2DD4BF;
            }
            QToolButton:checked {
                background-color: #0D9488;
                border-color: #2DD4BF;
            }
        """)
        for action in toolbar.actions():
            if not action.isSeparator():
                action.setIcon(self._tint_icon(action.icon(), "#F1F5F9"))
                widget = toolbar.widgetForAction(action)
                if isinstance(widget, QToolButton):
                    widget.setCursor(Qt.CursorShape.PointingHandCursor)

    def _format_log_html(self, message: str) -> str:
        ts = datetime.now().strftime('%H:%M:%S')
        color = "#CBD5E1"
        if "[SUCCESS]" in message:
            color = "#34D399"
        elif "[ERROR]" in message:
            color = "#F87171"
        elif "[PROGRESS]" in message:
            color = "#38BDF8"
        elif "[INFO]" in message:
            color = "#94A3B8"
        safe_msg = message.replace("<", "<").replace(">", ">")
        return f'<span style="color:#64748B;">[{ts}]</span> <span style="color:{color};">{safe_msg}</span>'

    # --------------------------------------------------------------------------
    # TAB 0: WELCOME & INTERACTIVE WORKFLOW LAUNCHER
    # --------------------------------------------------------------------------
    def init_tab_welcome(self):
        tab = QWidget()
        main_layout = QVBoxLayout(tab)
        main_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.setSpacing(26)
        main_layout.setContentsMargins(50, 36, 50, 36)

        header_box = QVBoxLayout()
        header_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_box.setSpacing(8)

        logo_label = QLabel()
        pixmap = QPixmap("docs/images/mammamia_logo.png")
        if not pixmap.isNull():
            logo_label.setPixmap(
                pixmap.scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        else:
            logo_label.setText("🌊 MAMMA MIA")
            logo_label.setStyleSheet("font-size: 30pt; font-weight: 800; color: #2DD4BF; letter-spacing: 2px;")
        logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_box.addWidget(logo_label)

        title_label = QLabel("Mamma Mia Toolbox")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setStyleSheet("font-size: 26pt; font-weight: 700; color: #F8FAFC;")
        header_box.addWidget(title_label)

        subtitle_label = QLabel("Polar Argo Release Simulation & Virtual Payload Mission Suite")
        subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle_label.setStyleSheet("font-size: 12.5pt; color: #94A3B8;")
        header_box.addWidget(subtitle_label)
        main_layout.addLayout(header_box)

        cards_grid = QGridLayout()
        cards_grid.setSpacing(18)

        steps_data = [
            (
                "STEP 1", "Release Points",
                "Click on the North Polar Stereographic map to select starting/release coordinates and UTC timestamps.",
                "Select Release Points →", 1
            ),
            (
                "STEP 2", "Simulation Config",
                "Configure Parcels Argo kernel physics, runtime, bathymetry sources, and execute advection runs.",
                "Configure Simulation →", 2
            ),
            (
                "STEP 3", "Pipeline Execution",
                "Attach virtual CTD sensors, apply realistic drift/noise models, and export missions to Zarr.",
                "Run Pipeline →", 3
            ),
            (
                "STEP 4", "Payload Viewer",
                "Inspect generated Campaign DataTrees and visualize virtual sensor measurements across polar tracks.",
                "Open Viewer →", 4
            ),
        ]

        for col, (badge, title, desc, btn_text, target_idx) in enumerate(steps_data):
            card = QFrame()
            card.setObjectName("StepCard")
            card.setFixedWidth(305)
            card.setMinimumHeight(250)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(20, 20, 20, 20)
            card_layout.setSpacing(10)

            badge_lbl = QLabel(badge)
            badge_lbl.setStyleSheet("color: #2DD4BF; font-weight: 800; font-size: 9.5pt; letter-spacing: 1px; background: transparent;")
            card_layout.addWidget(badge_lbl)

            title_lbl = QLabel(title)
            title_lbl.setStyleSheet("color: #F8FAFC; font-weight: 700; font-size: 13.5pt; background: transparent;")
            card_layout.addWidget(title_lbl)

            desc_lbl = QLabel(desc)
            desc_lbl.setWordWrap(True)
            desc_lbl.setStyleSheet("color: #CBD5E1; font-size: 10.5pt; line-height: 1.4; background: transparent;")
            card_layout.addWidget(desc_lbl)
            card_layout.addStretch()

            action_btn = QPushButton(btn_text)
            action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            action_btn.clicked.connect(lambda checked, idx=target_idx: self.tabs.setCurrentIndex(idx))
            card_layout.addWidget(action_btn)

            cards_grid.addWidget(card, 0, col)

        main_layout.addLayout(cards_grid)
        self.tabs.addTab(tab, "Home")

    # --------------------------------------------------------------------------
    # TAB 1: STARTING / RELEASE POINTS (STEP 1)
    # --------------------------------------------------------------------------
    def init_tab_release_pts(self):
        tab = QWidget()
        main_layout = QHBoxLayout(tab)
        main_layout.setContentsMargins(12, 12, 12, 12)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 8, 0)

        datetime_group = QGroupBox("Default Release Timestamp (UTC)")
        datetime_layout = QVBoxLayout(datetime_group)

        hint_lbl = QLabel("Applied to newly clicked release points (auto-updates environment time coverage):")
        hint_lbl.setWordWrap(True)
        hint_lbl.setStyleSheet("color: #CBD5E1; font-size: 10.5pt; background: transparent;")
        datetime_layout.addWidget(hint_lbl)

        dt_row = QHBoxLayout()
        now_utc = datetime.utcnow()
        self.input_year = QLineEdit(str(2000))
        self.input_year.setPlaceholderText("YYYY")
        self.input_month = QLineEdit(f"{1:02d}")
        self.input_month.setPlaceholderText("MM")
        self.input_day = QLineEdit(f"{1:02d}")
        self.input_day.setPlaceholderText("DD")
        self.input_time = QLineEdit("00:00:00")
        self.input_time.setPlaceholderText("HH:MM:SS")

        for lbl_txt, widget, w in [
            ("Year", self.input_year, 76),
            ("Month", self.input_month, 58),
            ("Day", self.input_day, 58),
            ("UTC Time", self.input_time, 112)
        ]:
            col_box = QVBoxLayout()
            l = QLabel(lbl_txt)
            l.setStyleSheet("color: #94A3B8; font-size: 10pt; background: transparent;")
            widget.setFixedWidth(w)
            col_box.addWidget(l)
            col_box.addWidget(widget)
            dt_row.addLayout(col_box)
        dt_row.addStretch()
        datetime_layout.addLayout(dt_row)
        left_layout.addWidget(datetime_group)

        points_group = QGroupBox("Starting / Release Points (Editable)")
        points_layout = QVBoxLayout(points_group)

        self.points_table = QTableWidget(0, 3)
        self.points_table.setAlternatingRowColors(True)
        self.points_table.setHorizontalHeaderLabels(["Latitude (°N)", "Longitude (°E)", "Release Time (UTC)"])
        self.points_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.points_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        points_layout.addWidget(self.points_table)

        btn_layout = QHBoxLayout()
        self.remove_point_btn = QPushButton("Remove Selected")
        self.remove_point_btn.clicked.connect(self.remove_selected_release_point)
        btn_layout.addWidget(self.remove_point_btn)

        self.clear_points_btn = QPushButton("Clear All")
        self.clear_points_btn.setObjectName("DangerBtn")
        self.clear_points_btn.clicked.connect(self.clear_release_points)
        btn_layout.addWidget(self.clear_points_btn)
        points_layout.addLayout(btn_layout)

        left_layout.addWidget(points_group)

        left_layout.addWidget(
            self._make_next_step_button("Proceed to Step 2: Simulation Config →", 2)
        )

        splitter.addWidget(left_panel)

        # Right Panel: Interactive Arctic Release Map
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(8, 0, 0, 0)

        top_bar = QHBoxLayout()
        self.release_canvas = MapCanvas(self, width=6, height=6)
        self.release_toolbar = NavigationToolbar2QT(self.release_canvas, self)
        self._style_mpl_toolbar(self.release_toolbar)
        top_bar.addWidget(self.release_toolbar)

        self.cursor_coord_lbl = QLabel("Click map to add release point (60°N – 90°N)")
        self.cursor_coord_lbl.setStyleSheet("color: #38BDF8; font-weight: 600; font-size: 14pt; padding-right: 8px;")
        # top_bar.addWidget(self.cursor_coord_lbl, alignment=Qt.AlignmentFlag.AlignRight)

        right_layout.addLayout(top_bar)
        right_layout.addWidget(self.release_canvas)

        self.release_canvas.mpl_connect('button_press_event', self.handle_release_map_click)
        self.release_canvas.mpl_connect('motion_notify_event', self.handle_release_map_hover)
        self.release_canvas.mpl_connect('button_release_event', self.handle_release_map_release)
        self._build_zoom_toast()

        splitter.addWidget(right_panel)
        splitter.setSizes([480, 960])

        self.tabs.addTab(tab, "1. Release Points")

    # --------------------------------------------------------------------------
    # TAB 2: SIMULATION CONFIGURATION (STEP 2)
    # --------------------------------------------------------------------------
    def init_tab_sim_config(self):
        tab = QWidget()
        main_layout = QHBoxLayout(tab)
        main_layout.setContentsMargins(12, 12, 12, 12)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        left_container = QWidget()
        left_layout = QVBoxLayout(left_container)
        left_layout.setContentsMargins(0, 0, 8, 0)

        sub_tabs = QTabWidget()
        sub_tabs.setObjectName("SubTabs")

        # --- Sub-tab A: Mission & Output ---
        sub_mission = QWidget()
        sub_mission_layout = QVBoxLayout(sub_mission)

        out_group = QGroupBox("Output Destination")
        out_form = QFormLayout(out_group)

        folder_layout = QHBoxLayout()
        self.input_sim_folder = QLineEdit(self.default_path)
        self.input_sim_folder.textChanged.connect(self.sync_workspace_paths)
        folder_btn = QPushButton("Browse...")
        folder_btn.clicked.connect(self.browse_sim_folder)
        folder_layout.addWidget(self.input_sim_folder)
        folder_layout.addWidget(folder_btn)

        self.input_spec_filename = QLineEdit("simulation_spec.toml")
        self.input_output_file = QLineEdit("argo_simulation.zarr")

        out_form.addRow("Simulation Folder:", folder_layout)
        out_form.addRow("Spec Filename:", self.input_spec_filename)
        out_form.addRow("Output Zarr File:", self.input_output_file)
        sub_mission_layout.addWidget(out_group)

        mission_group = QGroupBox("Mission Timing & Depths")
        mission_form = QFormLayout(mission_group)
        self.input_mission_name = QLineEdit("polar argo_deployment")
        self.input_description = QLineEdit("Polar Argo float deployment in Arctic")
        self.input_mission_type = QLineEdit("example Polar campaign test case")
        self.input_depth_ini = QLineEdit("5.00")
        self.input_depth_ini.setToolTip("Enter a single depth for all release points, or comma-separated values matching release point count.")
        self.input_runtime = QLineEdit("365")
        self.input_timedelta = QLineEdit("15")
        self.input_output_timedelta = QLineEdit("15")
        self.input_overwrite = QCheckBox("Overwrite existing Zarr output")
        self.input_overwrite.setChecked(True)

        mission_form.addRow("Mission Name:", self.input_mission_name)
        mission_form.addRow("Description:", self.input_description)
        mission_form.addRow("Mission Type:", self.input_mission_type)
        mission_form.addRow("Initial Depth(s) (m):", self.input_depth_ini)
        mission_form.addRow("Runtime (days):", self.input_runtime)
        mission_form.addRow("Advection Step (min):", self.input_timedelta)
        mission_form.addRow("Output Interval (min):", self.input_output_timedelta)
        mission_form.addRow("", self.input_overwrite)
        sub_mission_layout.addWidget(mission_group)
        sub_mission_layout.addStretch()
        sub_tabs.addTab(sub_mission, "Mission & Output")

        # --- Sub-tab B: Environment & Forcing ---
        sub_env = QWidget()
        sub_env_layout = QVBoxLayout(sub_env)

        env_group = QGroupBox("Spatial & Temporal Domain")
        env_form = QFormLayout(env_group)
        self.input_lat_max = QLineEdit("90")
        self.input_lat_min = QLineEdit("60")
        self.input_lon_max = QLineEdit("180")
        self.input_lon_min = QLineEdit("-180")
        self.input_vert_max = QLineEdit("3000")
        self.input_time_start = QLineEdit("")
        self.input_time_end = QLineEdit("")

        env_form.addRow("Max Latitude (°N):", self.input_lat_max)
        env_form.addRow("Min Latitude (°N):", self.input_lat_min)
        env_form.addRow("Max Longitude (°E):", self.input_lon_max)
        env_form.addRow("Min Longitude (°E):", self.input_lon_min)
        env_form.addRow("Max Depth (m):", self.input_vert_max)
        env_form.addRow("Coverage Start (Auto):", self.input_time_start)
        env_form.addRow("Coverage End (Auto):", self.input_time_end)
        sub_env_layout.addWidget(env_group)

        sensor_group = QGroupBox("Ocean Velocity & Bathymetry Sources")
        sensor_form = QFormLayout(sensor_group)
        self.input_u_source = QLineEdit("cmems_mod_glo_phy_my_0.083deg_P1M-m")
        self.input_u_var = QLineEdit("uo")
        self.input_v_source = QLineEdit("cmems_mod_glo_phy_my_0.083deg_P1M-m")
        self.input_v_var = QLineEdit("vo")
        self.input_depth_source = QLineEdit("cmems_mod_glo_phy_my_0.083deg_static")
        self.input_depth_var = QLineEdit("deptho")

        sensor_form.addRow("U-Velocity Source ID:", self.input_u_source)
        sensor_form.addRow("U-Velocity Variable:", self.input_u_var)
        sensor_form.addRow("V-Velocity Source ID:", self.input_v_source)
        sensor_form.addRow("V-Velocity Variable:", self.input_v_var)
        sensor_form.addRow("Bathymetry Source ID:", self.input_depth_source)
        sensor_form.addRow("Bathymetry Variable:", self.input_depth_var)
        sub_env_layout.addWidget(sensor_group)
        sub_env_layout.addStretch()
        sub_tabs.addTab(sub_env, "Environment & Sources")

        # --- Sub-tab C: Argo Kernel Physics ---
        sub_kernel = QWidget()
        sub_kernel_layout = QVBoxLayout(sub_kernel)

        kernel_group = QGroupBox("Argo Profiling & Diffusion Parameters")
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

        kernel_form.addRow("Min Profiling Depth (m):", self.input_mindepth)
        kernel_form.addRow("Parking / Drift Depth (m):", self.input_driftdepth)
        kernel_form.addRow("Max Profile Depth (m):", self.input_maxdepth)
        kernel_form.addRow("Vertical Speed (m/s):", self.input_v_speed)
        kernel_form.addRow("Total Cycle Time (sec):", self.input_cycletime)
        kernel_form.addRow("Drift Phase Time (sec):", self.input_drifttime)
        kernel_form.addRow("Kh Zonal Diffusivity (m²/s):", self.input_kh_zonal)
        kernel_form.addRow("Kh Meridional Diffusivity (m²/s):", self.input_kh_meridional)
        kernel_form.addRow("Dres Resolution:", self.input_dres)
        sub_kernel_layout.addWidget(kernel_group)
        sub_kernel_layout.addStretch()
        sub_tabs.addTab(sub_kernel, "Kernel Physics")

        left_layout.addWidget(sub_tabs)

        toml_preview_group = QGroupBox("Generated Simulation TOML")
        toml_layout = QVBoxLayout(toml_preview_group)

        self.toml_editor = QTextEdit()
        self.toml_editor.setFixedHeight(125)
        self.toml_editor.setObjectName("TerminalLog")
        toml_layout.addWidget(self.toml_editor)

        btn_action_layout = QHBoxLayout()
        self.preview_toml_btn = QPushButton("Generate / Save TOML")
        self.preview_toml_btn.clicked.connect(self.generate_sim_toml)
        btn_action_layout.addWidget(self.preview_toml_btn)

        self.run_sim_btn = QPushButton("▶  Run Parcels Simulation")
        self.run_sim_btn.setObjectName("PrimaryBtn")
        self.run_sim_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.run_sim_btn.clicked.connect(self.run_simulation_thread)
        btn_action_layout.addWidget(self.run_sim_btn)

        toml_layout.addLayout(btn_action_layout)
        left_layout.addWidget(toml_preview_group)

        left_layout.addWidget(
            self._make_next_step_button("Proceed to Step 3: Pipeline Execution →", 3)
        )

        splitter.addWidget(left_container)

        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(8, 0, 0, 0)

        log_header_layout = QHBoxLayout()
        lbl_log = QLabel("Simulation Execution Console")
        lbl_log.setStyleSheet("font-weight: 700; color: #38BDF8; font-size: 11.5pt;")
        log_header_layout.addWidget(lbl_log)

        self.spinner_bar = QProgressBar()
        self.spinner_bar.setRange(0, 0)
        self.spinner_bar.hide()
        self.spinner_bar.setMaximumWidth(180)
        log_header_layout.addWidget(self.spinner_bar, alignment=Qt.AlignmentFlag.AlignRight)
        right_layout.addLayout(log_header_layout)

        self.sim_log_output = QTextEdit()
        self.sim_log_output.setReadOnly(True)
        self.sim_log_output.setObjectName("TerminalLog")
        right_layout.addWidget(self.sim_log_output)

        splitter.addWidget(right_container)
        splitter.setSizes([740, 700])

        for field in [self.input_year, self.input_month, self.input_day, self.input_time, self.input_runtime]:
            field.textChanged.connect(self.update_time_ranges)
        self.update_time_ranges()

        self.tabs.addTab(tab, "2. Simulation Config")

    # --------------------------------------------------------------------------
    # TAB 3: MAMMA MIA PIPELINE EXECUTION (STEP 3)
    # --------------------------------------------------------------------------
    def init_tab_pipeline(self):
        tab = QWidget()
        main_layout = QHBoxLayout(tab)
        main_layout.setContentsMargins(12, 12, 12, 12)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        left_container = QWidget()
        left_layout = QVBoxLayout(left_container)
        left_layout.setContentsMargins(0, 0, 8, 0)

        pipe_sub_tabs = QTabWidget()
        pipe_sub_tabs.setObjectName("SubTabs")

        sub_camp = QWidget()
        sub_camp_layout = QVBoxLayout(sub_camp)

        io_group = QGroupBox("Pipeline Files & Campaign Metadata")
        io_form = QFormLayout(io_group)

        spec_file_layout = QHBoxLayout()
        self.input_pipeline_spec = QLineEdit(f"{self.default_path}/pipeline_mission_spec.toml")
        browse_spec_btn = QPushButton("Browse...")
        browse_spec_btn.clicked.connect(self.browse_pipeline_spec)
        spec_file_layout.addWidget(self.input_pipeline_spec)
        spec_file_layout.addWidget(browse_spec_btn)

        self.input_pipe_traj_path = QLineEdit(f"{self.default_path}/argo_simulation.zarr")
        self.input_pipe_traj_dim = QLineEdit("trajectory")
        self.input_pipe_zarr = QLineEdit(f"{self.default_path}/argo_mammamia.zarr")
        self.input_pipe_mission_name = QLineEdit("Polar Argo Deployment")
        self.input_pipe_summary = QLineEdit("Virtual argo mission")
        self.input_pipe_campaign_name = QLineEdit("Polar Argo mission")
        self.input_pipe_campaign_desc = QLineEdit("Argo float simulation")
        self.input_pipe_timestep = QLineEdit("600")
        self.input_pipe_obs_error = QCheckBox("Apply realistic sensor observation errors (drift, noise, accuracy)")
        self.input_pipe_obs_error.setChecked(True)

        io_form.addRow("Pipeline Spec TOML:", spec_file_layout)
        io_form.addRow("Input Trajectory Zarr:", self.input_pipe_traj_path)
        io_form.addRow("Trajectory Dimension:", self.input_pipe_traj_dim)
        io_form.addRow("Output Campaign Zarr:", self.input_pipe_zarr)
        io_form.addRow("Mission Name:", self.input_pipe_mission_name)
        io_form.addRow("Mission Summary:", self.input_pipe_summary)
        io_form.addRow("Campaign Name:", self.input_pipe_campaign_name)
        io_form.addRow("Campaign Description:", self.input_pipe_campaign_desc)
        io_form.addRow("Sampling Step (sec):", self.input_pipe_timestep)
        io_form.addRow("", self.input_pipe_obs_error)
        sub_camp_layout.addWidget(io_group)
        sub_camp_layout.addStretch()
        pipe_sub_tabs.addTab(sub_camp, "Campaign & I/O")

        sub_plat = QWidget()
        sub_plat_layout = QVBoxLayout(sub_plat)

        plat_group = QGroupBox("Platform Dynamics [specification.platform]")
        plat_form = QFormLayout(plat_group)
        self.input_pipe_plat_type = QLineEdit("argo")
        self.input_pipe_nmea = QCheckBox("Use NMEA coordinate formatting")
        self.input_pipe_nmea.setChecked(False)
        self.input_pipe_ascent = QLineEdit("0.05")
        self.input_pipe_descent = QLineEdit("-0.05")
        self.input_pipe_near_surface = QLineEdit("1")

        plat_form.addRow("Platform Type:", self.input_pipe_plat_type)
        plat_form.addRow("Ascent Threshold (m/s):", self.input_pipe_ascent)
        plat_form.addRow("Descent Threshold (m/s):", self.input_pipe_descent)
        plat_form.addRow("Near-Surface Threshold (m):", self.input_pipe_near_surface)
        plat_form.addRow("", self.input_pipe_nmea)
        sub_plat_layout.addWidget(plat_group)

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
        sub_plat_layout.addWidget(nav_group)
        sub_plat_layout.addStretch()
        pipe_sub_tabs.addTab(sub_plat, "Platform & Nav")

        sub_ctd = QWidget()
        sub_ctd_layout = QVBoxLayout(sub_ctd)
        ctd_scroll = QScrollArea()
        ctd_scroll.setWidgetResizable(True)
        ctd_scroll_widget = QWidget()
        ctd_scroll_inner = QVBoxLayout(ctd_scroll_widget)

        temp_group = QGroupBox("Conservative Temperature [ctd.conservative_temperature]")
        temp_form = QFormLayout(temp_group)
        self.input_ctd_temp_source = QLineEdit("cmems_mod_glo_phy_my_0.083deg_P1M-m")
        self.input_ctd_temp_var = QLineEdit("thetao")
        self.input_ctd_temp_acc = QLineEdit("0.001")
        self.input_ctd_temp_res = QLineEdit("0.0001")
        self.input_ctd_temp_drift = QLineEdit("0.0002")
        self.input_ctd_temp_range = QLineEdit("-5, 42")
        self.input_ctd_temp_pct = QCheckBox("Use percentage errors")
        self.input_ctd_temp_noise = QLineEdit("0.0005")

        temp_form.addRow("Source ID:", self.input_ctd_temp_source)
        temp_form.addRow("Variable Name:", self.input_ctd_temp_var)
        temp_form.addRow("Accuracy / Resolution:", self._pair_row(self.input_ctd_temp_acc, self.input_ctd_temp_res))
        temp_form.addRow("Drift/Mo / Noise Std:", self._pair_row(self.input_ctd_temp_drift, self.input_ctd_temp_noise))
        temp_form.addRow("Valid Range [min, max]:", self.input_ctd_temp_range)
        temp_form.addRow("", self.input_ctd_temp_pct)
        ctd_scroll_inner.addWidget(temp_group)

        sal_group = QGroupBox("Absolute Salinity [ctd.absolute_salinity]")
        sal_form = QFormLayout(sal_group)
        self.input_ctd_sal_source = QLineEdit("cmems_mod_glo_phy_my_0.083deg_P1M-m")
        self.input_ctd_sal_var = QLineEdit("so")
        self.input_ctd_sal_acc = QLineEdit("0.005")
        self.input_ctd_sal_res = QLineEdit("0.0001")
        self.input_ctd_sal_drift = QLineEdit("0.0003")
        self.input_ctd_sal_range = QLineEdit("0, 42")
        self.input_ctd_sal_pct = QCheckBox("Use percentage errors")
        self.input_ctd_sal_noise = QLineEdit("0.0005")

        sal_form.addRow("Source ID:", self.input_ctd_sal_source)
        sal_form.addRow("Variable Name:", self.input_ctd_sal_var)
        sal_form.addRow("Accuracy / Resolution:", self._pair_row(self.input_ctd_sal_acc, self.input_ctd_sal_res))
        sal_form.addRow("Drift/Mo / Noise Std:", self._pair_row(self.input_ctd_sal_drift, self.input_ctd_sal_noise))
        sal_form.addRow("Valid Range [min, max]:", self.input_ctd_sal_range)
        sal_form.addRow("", self.input_ctd_sal_pct)
        ctd_scroll_inner.addWidget(sal_group)

        pres_group = QGroupBox("Pressure [ctd.pressure]")
        pres_form = QFormLayout(pres_group)
        self.input_ctd_pres_source = QLineEdit("")
        self.input_ctd_pres_var = QLineEdit("pressure")
        self.input_ctd_pres_acc = QLineEdit("-999.999")
        self.input_ctd_pres_res = QLineEdit("-999.999")
        self.input_ctd_pres_drift = QLineEdit("-999.999")
        self.input_ctd_pres_range = QLineEdit("-999.999, -999.999")
        self.input_ctd_pres_pct = QCheckBox("Use percentage errors")
        self.input_ctd_pres_noise = QLineEdit("-999.999")

        pres_form.addRow("Source ID:", self.input_ctd_pres_source)
        pres_form.addRow("Variable Name:", self.input_ctd_pres_var)
        pres_form.addRow("Accuracy / Resolution:", self._pair_row(self.input_ctd_pres_acc, self.input_ctd_pres_res))
        pres_form.addRow("Drift/Mo / Noise Std:", self._pair_row(self.input_ctd_pres_drift, self.input_ctd_pres_noise))
        pres_form.addRow("Valid Range [min, max]:", self.input_ctd_pres_range)
        pres_form.addRow("", self.input_ctd_pres_pct)
        ctd_scroll_inner.addWidget(pres_group)

        ctd_scroll.setWidget(ctd_scroll_widget)
        sub_ctd_layout.addWidget(ctd_scroll)
        pipe_sub_tabs.addTab(sub_ctd, "CTD Sensor Specs")

        left_layout.addWidget(pipe_sub_tabs)

        pipe_toml_preview_group = QGroupBox("Generated Pipeline TOML")
        pipe_toml_layout = QVBoxLayout(pipe_toml_preview_group)

        self.pipeline_toml_editor = QTextEdit()
        self.pipeline_toml_editor.setFixedHeight(125)
        self.pipeline_toml_editor.setObjectName("TerminalLog")
        pipe_toml_layout.addWidget(self.pipeline_toml_editor)

        btn_action_layout = QHBoxLayout()
        self.preview_pipeline_toml_btn = QPushButton("Generate / Save TOML")
        self.preview_pipeline_toml_btn.clicked.connect(self.generate_pipeline_toml)
        btn_action_layout.addWidget(self.preview_pipeline_toml_btn)

        self.run_pipeline_btn = QPushButton("▶  Run Mamma Mia Pipeline")
        self.run_pipeline_btn.setObjectName("PrimaryBtn")
        self.run_pipeline_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.run_pipeline_btn.clicked.connect(self.run_pipeline_thread)
        btn_action_layout.addWidget(self.run_pipeline_btn)

        pipe_toml_layout.addLayout(btn_action_layout)
        left_layout.addWidget(pipe_toml_preview_group)

        left_layout.addWidget(
            self._make_next_step_button("Proceed to Step 4: Payload Viewer →", 4)
        )

        splitter.addWidget(left_container)

        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(8, 0, 0, 0)

        log_header_layout = QHBoxLayout()
        lbl_pipe_log = QLabel("Pipeline Execution Console")
        lbl_pipe_log.setStyleSheet("font-weight: 700; color: #38BDF8; font-size: 11.5pt;")
        log_header_layout.addWidget(lbl_pipe_log)

        self.pipeline_spinner_bar = QProgressBar()
        self.pipeline_spinner_bar.setRange(0, 0)
        self.pipeline_spinner_bar.hide()
        self.pipeline_spinner_bar.setMaximumWidth(180)
        log_header_layout.addWidget(self.pipeline_spinner_bar, alignment=Qt.AlignmentFlag.AlignRight)
        right_layout.addLayout(log_header_layout)

        self.pipeline_log_output = QTextEdit()
        self.pipeline_log_output.setReadOnly(True)
        self.pipeline_log_output.setObjectName("TerminalLog")
        right_layout.addWidget(self.pipeline_log_output)

        splitter.addWidget(right_container)
        splitter.setSizes([740, 700])

        self.tabs.addTab(tab, "3. Pipeline Execution")

    def _pair_row(self, w1: QWidget, w2: QWidget) -> QWidget:
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(w1)
        layout.addWidget(w2)
        return container

    def _make_next_step_button(self, text: str, target_index: int) -> QPushButton:
            btn = QPushButton(text)
            btn.setObjectName("PrimaryBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda: self.tabs.setCurrentIndex(target_index))
            return btn
    
    # --------------------------------------------------------------------------
    # TAB 4: PAYLOAD SENSOR VIEWER (STEP 4)
    # --------------------------------------------------------------------------
    def init_tab_viewer(self):
        tab = QWidget()
        main_layout = QHBoxLayout(tab)
        main_layout.setContentsMargins(12, 12, 12, 12)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        control_panel = QWidget()
        control_layout = QVBoxLayout(control_panel)
        control_layout.setContentsMargins(0, 0, 8, 0)

        dtree_group = QGroupBox("Campaign DataTree Explorer")
        dtree_layout = QVBoxLayout(dtree_group)

        self.open_dtree_btn = QPushButton("📂  Open Campaign .zarr Store...")
        self.open_dtree_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_dtree_btn.clicked.connect(self.load_datatree)
        dtree_layout.addWidget(self.open_dtree_btn)

        self.loaded_zarr_lbl = QLabel("No dataset loaded")
        self.loaded_zarr_lbl.setStyleSheet("color: #94A3B8; font-size: 10pt; background: transparent;")
        self.loaded_zarr_lbl.setWordWrap(True)
        dtree_layout.addWidget(self.loaded_zarr_lbl)

        dtree_layout.addWidget(QLabel("1. Mission Node:"))
        self.mission_combo = QComboBox()
        self.mission_combo.currentIndexChanged.connect(self.update_sensor_list)
        dtree_layout.addWidget(self.mission_combo)

        dtree_layout.addWidget(QLabel("2. Payload Sensor:"))
        self.sensor_combo = QComboBox()
        self.sensor_combo.currentIndexChanged.connect(self.update_parameter_list)
        dtree_layout.addWidget(self.sensor_combo)

        dtree_layout.addWidget(QLabel("3. Parameter to Color-Map:"))
        self.param_combo = QComboBox()
        dtree_layout.addWidget(self.param_combo)

        plot_btns = QHBoxLayout()
        self.plot_btn = QPushButton("Plot on Map")
        self.plot_btn.setObjectName("PrimaryBtn")
        self.plot_btn.clicked.connect(self.plot_sensor_parameter)
        plot_btns.addWidget(self.plot_btn)

        self.clear_map_btn = QPushButton("Clear Map")
        self.clear_map_btn.setObjectName("DangerBtn")
        self.clear_map_btn.clicked.connect(self.clear_map)
        plot_btns.addWidget(self.clear_map_btn)
        dtree_layout.addLayout(plot_btns)

        control_layout.addWidget(dtree_group)

        cbar_group = QGroupBox("Active Colorbar Scale")
        cbar_layout = QVBoxLayout(cbar_group)
        self.cbar_canvas = ColorbarCanvas(self)
        self.cbar_canvas.setFixedHeight(80)
        cbar_layout.addWidget(self.cbar_canvas)
        control_layout.addWidget(cbar_group)

        log_lbl = QLabel("Viewer Activity Log")
        log_lbl.setStyleSheet("font-weight: 700; color: #38BDF8; font-size: 11.5pt; margin-top: 4px;")
        control_layout.addWidget(log_lbl)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setObjectName("TerminalLog")
        control_layout.addWidget(self.log_output)

        splitter.addWidget(control_panel)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(8, 0, 0, 0)
        self.canvas = MapCanvas(self, width=6, height=6)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self._style_mpl_toolbar(self.toolbar)
        right_layout.addWidget(self.toolbar)
        right_layout.addWidget(self.canvas)
        splitter.addWidget(right_panel)
        splitter.setSizes([450, 990])

        self.tabs.addTab(tab, "4. Payload Viewer")

    # ==========================================================================
    # SYNCHRONIZATION & HELPER LOGIC
    # ==========================================================================
    def sync_workspace_paths(self, new_folder: str):
        folder = new_folder.strip()
        if not folder:
            return
        self.status_run_dir_lbl.setText(f"Workspace: {folder}")
        sim_out_name = self.input_output_file.text().strip() or "argo_simulation.zarr"
        self.input_pipeline_spec.setText(f"{folder}/pipeline_mission_spec.toml")
        self.input_pipe_traj_path.setText(f"{folder}/{sim_out_name}")
        self.input_pipe_zarr.setText(f"{folder}/argo_mammamia.zarr")

    def update_time_ranges(self):
        try:
            year = int(self.input_year.text() or 0)
            month = int(self.input_month.text() or 0)
            day = int(self.input_day.text() or 0)
            time_str = self.input_time.text()

            time_parts = [int(p) for p in time_str.split(":") if p.isdigit()]
            hour = time_parts[0] if len(time_parts) > 0 else 0
            minute = time_parts[1] if len(time_parts) > 1 else 0
            second = time_parts[2] if len(time_parts) > 2 else 0

            base_dt = datetime(year, month, day, hour, minute, second)
            runtime_days = int(self.input_runtime.text() or 0)

            start_dt = base_dt - relativedelta(months=1)
            end_dt = base_dt + timedelta(days=runtime_days) + relativedelta(months=1)

            self.input_time_start.setText(start_dt.strftime("%Y-%m-%dT%H:%M:%S"))
            self.input_time_end.setText(end_dt.strftime("%Y-%m-%dT%H:%M:%S"))
        except (ValueError, IndexError):
            pass

    # ==========================================================================
    # TAB 1 (RELEASE POINTS) METHODS
    # ==========================================================================
    def handle_release_map_hover(self, event):
        if event.xdata is not None and event.ydata is not None and event.inaxes == self.release_canvas.axes:
            target_crs = ccrs.PlateCarree()
            lon, lat = target_crs.transform_point(event.xdata, event.ydata, self.release_canvas.axes.projection)
            if 60 <= lat <= 90:
                self.cursor_coord_lbl.setText(f"Lat: {lat:.3f}°N  |  Lon: {lon:.3f}°E")
            else:
                self.cursor_coord_lbl.setText("Outside Arctic Domain (< 60°N)")

    # --- Zoom/pan warning banner -------------------------------------------
    def _build_zoom_toast(self):
        self.zoom_toast = QLabel(self.release_canvas)
        self.zoom_toast.setWordWrap(True)
        self.zoom_toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_toast.setStyleSheet("""
            QLabel {
                background-color: #78350F;
                color: #FEF3C7;
                border: 1px solid #F59E0B;
                border-radius: 8px;
                padding: 10px 14px;
                font-size: 11pt;
                font-weight: 600;
            }
        """)
        self.zoom_toast.hide()
        self.zoom_toast_timer = QTimer(self)
        self.zoom_toast_timer.setSingleShot(True)
        self.zoom_toast_timer.timeout.connect(self.zoom_toast.hide)

    def _show_zoom_toast(self, text):
        self.zoom_toast.setText(text)
        self.zoom_toast.setFixedWidth(max(200, min(560, self.release_canvas.width() - 40)))
        self.zoom_toast.adjustSize()
        self.zoom_toast.move((self.release_canvas.width() - self.zoom_toast.width()) // 2, 16)
        self.zoom_toast.raise_()
        self.zoom_toast.show()
        self.zoom_toast_timer.start(5000)

    def _active_toolbar_tool(self):
        """Returns 'Zoom', 'Pan' or None for the release-map toolbar."""
        mode = str(self.release_toolbar.mode).lower()
        if not mode:
            return None
        return "Pan" if "pan" in mode else "Zoom"

    # --- Map click handling -------------------------------------------------
    def handle_release_map_click(self, event):
        if event.button != 1:
            return

        # Zoom/pan active: don't add a point, but remember where the press was
        # so that on release we can tell a single click from a box-zoom drag.
        if self._active_toolbar_tool() is not None:
            if event.inaxes == self.release_canvas.axes:
                self._press_pos = (event.x, event.y)
            return

        self._press_pos = None
        if event.xdata is not None and event.ydata is not None and event.inaxes == self.release_canvas.axes:
            target_crs = ccrs.PlateCarree()
            lon, lat = target_crs.transform_point(event.xdata, event.ydata, self.release_canvas.axes.projection)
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

                self.redraw_release_points()
                self.status_points_lbl.setText(f"Release Points: {self.points_table.rowCount()}")
                self.status_bar.showMessage(f"Added release point #{row_position + 1} at ({lat:.4f}°N, {lon:.4f}°E)", 4000)

    def handle_release_map_release(self, event):
        if self._press_pos is None:
            return
        x0, y0 = self._press_pos
        self._press_pos = None

        tool = self._active_toolbar_tool()
        if tool is None or event.x is None or event.y is None:
            return

        # A drag (box zoom / pan) moves the cursor; a plain click barely does.
        if math.hypot(event.x - x0, event.y - y0) <= 4:
            msg = (f"{tool} mode is active, so clicks won't place release points. "
                   f"Click the {tool.lower()} button in the toolbar again to turn it off, "
                   f"then click the map to add a point.")
            self._show_zoom_toast(msg)
            self.status_bar.showMessage(f"{tool} mode is on – disable it in the map toolbar to place release points.", 5000)

    def clear_release_points(self):
        self.points_table.setRowCount(0)
        self.redraw_release_points()   # removes markers only, keeps zoom
        self.status_points_lbl.setText("Release Points: 0")
        self.status_bar.showMessage("Cleared all release points.", 3000)

    def redraw_release_points(self):
        ax = self.release_canvas.axes

        # Remove only our markers/labels; leave the base map and current view untouched
        for artist in self._release_artists:
            try:
                artist.remove()
            except (ValueError, NotImplementedError):
                pass
        self._release_artists.clear()

        xlim, ylim = ax.get_xlim(), ax.get_ylim()

        lats, lons = [], []
        for row in range(self.points_table.rowCount()):
            try:
                lat = float(self.points_table.item(row, 0).text())
                lon = float(self.points_table.item(row, 1).text())
                lats.append(lat)
                lons.append(lon)
            except (ValueError, AttributeError):
                continue

        if lats and lons:
            sc = ax.scatter(
                lons, lats, marker='o', s=80, facecolor='#2DD4BF', edgecolor='#0F172A',
                linewidth=1.3, transform=ccrs.PlateCarree(), zorder=4
            )
            self._release_artists.append(sc)
            for idx, (lon, lat) in enumerate(zip(lons, lats), 1):
                txt = ax.text(
                    lon, lat, f"  R{idx}", color='#F8FAFC', fontsize=10, fontweight='bold',
                    transform=ccrs.PlateCarree(), zorder=5
                )
                self._release_artists.append(txt)

        # Belt and braces: make sure adding artists never changes the view
        ax.set_xlim(xlim)
        ax.set_ylim(ylim)
        self.release_canvas.draw_idle()

    def remove_selected_release_point(self):
        selected_rows = self.points_table.selectionModel().selectedRows()
        if not selected_rows:
            return
        for index in sorted(selected_rows, reverse=True):
            self.points_table.removeRow(index.row())
        self.redraw_release_points()
        self.status_points_lbl.setText(f"Release Points: {self.points_table.rowCount()}")

    # ==========================================================================
    # TOML WRITING (GENERATE WITHOUT RUNNING)
    # ==========================================================================
    def _write_toml_file(self, path: Path, content: str, log_fn) -> bool:
        """Write TOML content to disk, creating parent dirs. Returns True on success."""
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        except OSError as e:
            QMessageBox.critical(self, "Write Failed", f"Could not write TOML to:\n{path}\n\n{e}")
            log_fn(f"[ERROR] Failed to write TOML: {e}")
            return False
        log_fn(f"[SUCCESS] TOML written to {path.resolve()}")
        self.status_bar.showMessage(f"TOML saved: {path}", 5000)
        return True

    def generate_sim_toml(self):
        output_dir = self.input_sim_folder.text().strip()
        spec_filename = self.input_spec_filename.text().strip()
        if not output_dir or not spec_filename:
            QMessageBox.warning(self, "Missing Path", "Please specify both a simulation folder and spec filename.")
            return
        toml_content = self.build_toml_string()
        if not toml_content:
            return
        self._write_toml_file(Path(output_dir) / spec_filename, toml_content, self.append_sim_log)

    def generate_pipeline_toml(self):
        spec_file = self.input_pipeline_spec.text().strip()
        if not spec_file:
            QMessageBox.warning(self, "Missing Spec File", "Please select a valid specification TOML path.")
            return
        toml_content = self.build_pipeline_toml_string()
        if not toml_content:
            return
        self._write_toml_file(Path(spec_file), toml_content, self.append_pipeline_log)

    # ==========================================================================
    # TAB 2 (SIMULATION CONFIG) METHODS
    # ==========================================================================
    def browse_sim_folder(self):
        dir_name = QFileDialog.getExistingDirectory(self, "Select Simulation Output Directory", "")
        if dir_name:
            self.input_sim_folder.setText(dir_name)

    def build_toml_string(self):
        row_count = self.points_table.rowCount()
        if row_count == 0:
            QMessageBox.warning(self, "No Release Points", "Please add at least one release point in '1. Release Points' first.")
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
            QMessageBox.warning(
                self, "Depth Count Mismatch",
                f"Initial depths count ({len(depth_parts)}) does not match release point count ({row_count})."
            )
            return None

        lats, lons, datetimes = [], [], []
        for row in range(row_count):
            lats.append(float(self.points_table.item(row, 0).text()))
            lons.append(float(self.points_table.item(row, 1).text()))
            dt_raw = self.points_table.item(row, 2).text().strip()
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
        self.status_bar.showMessage("Simulation TOML generated.", 3000)
        return toml_content

    def run_simulation_thread(self):
        output_dir = self.input_sim_folder.text().strip()
        spec_filename = self.input_spec_filename.text().strip()

        if not output_dir or not spec_filename:
            QMessageBox.warning(self, "Missing Path", "Please specify both a simulation folder and spec filename.")
            return

        toml_content = self.build_toml_string()
        if not toml_content:
            return

        self.run_sim_btn.setEnabled(False)
        self.spinner_bar.show()
        self.status_bar.showMessage("Running Parcels simulation in background...")

        self.sim_log_output.clear()
        self.append_sim_log("[INFO] Launching simulation background worker...")

        self.sim_thread = SimulationWorker(output_dir, spec_filename, toml_content)
        self.sim_thread.log_signal.connect(self.append_sim_log)
        self.sim_thread.finished_signal.connect(self.on_simulation_finished)
        self.sim_thread.start()

    def append_sim_log(self, message):
        self.sim_log_output.append(self._format_log_html(message))
        self.sim_log_output.verticalScrollBar().setValue(self.sim_log_output.verticalScrollBar().maximum())

    def on_simulation_finished(self, success, summary_msg):
        self.run_sim_btn.setEnabled(True)
        self.spinner_bar.hide()
        if success:
            self.status_bar.showMessage("Simulation completed successfully.", 5000)
            QMessageBox.information(self, "Simulation Complete", summary_msg)
        else:
            self.status_bar.showMessage("Simulation failed.", 5000)
            QMessageBox.critical(self, "Simulation Error", f"Simulation failed:\n{summary_msg}")

    # ==========================================================================
    # TAB 3 (PIPELINE EXECUTION) METHODS
    # ==========================================================================
    def browse_pipeline_spec(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Pipeline Specification TOML",
            f"{self.default_path}/pipeline_mission_spec.toml", "TOML Files (*.toml)"
        )
        if file_path:
            self.input_pipeline_spec.setText(file_path)

    def build_pipeline_toml_string(self):
        toml_content = f"""[specification]

[specification.platform]
type = "{self.input_pipe_plat_type.text().strip()}"
NMEA_coordinates = {str(self.input_pipe_nmea.isChecked()).lower()}
ascent_thresh = {self.input_pipe_ascent.text().strip()}
descent_thresh = {self.input_pipe_descent.text().strip()}
near_surface_thresh = {self.input_pipe_near_surface.text().strip()}

[specification.trajectory]
path = "{self.input_pipe_traj_path.text().strip()}"
dimension = "{self.input_pipe_traj_dim.text().strip()}"

[specification.environment.extent]
geospatial_lat_max = {self.input_lat_max.text()}
geospatial_lat_min = {self.input_lat_min.text()}
geospatial_lon_max = {self.input_lon_max.text()}
geospatial_lon_min = {self.input_lon_min.text()}
geospatial_vertical_max = {self.input_vert_max.text()}
time_coverage_start = "{self.input_time_start.text()}"
time_coverage_end = "{self.input_time_end.text()}"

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
        self.status_bar.showMessage("Pipeline TOML generated.", 3000)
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
        self.status_bar.showMessage("Executing Mamma Mia pipeline in background...")

        self.pipeline_log_output.clear()
        self.append_pipeline_log("[INFO] Launching Mamma Mia pipeline background worker...")

        self.pipeline_thread = PipelineWorker(config_dict, pipeline_toml_content)
        self.pipeline_thread.log_signal.connect(self.append_pipeline_log)
        self.pipeline_thread.finished_signal.connect(self.on_pipeline_finished)
        self.pipeline_thread.start()

    def append_pipeline_log(self, message):
        self.pipeline_log_output.append(self._format_log_html(message))
        self.pipeline_log_output.verticalScrollBar().setValue(self.pipeline_log_output.verticalScrollBar().maximum())

    def on_pipeline_finished(self, success, summary_msg):
        self.run_pipeline_btn.setEnabled(True)
        self.pipeline_spinner_bar.hide()
        if success:
            self.status_bar.showMessage("Pipeline execution complete.", 5000)
            QMessageBox.information(self, "Pipeline Success", summary_msg)
        else:
            self.status_bar.showMessage("Pipeline execution failed.", 5000)
            QMessageBox.critical(self, "Pipeline Error", f"Pipeline execution failed:\n{summary_msg}")

    # ==========================================================================
    # TAB 4 (PAYLOAD VIEWER) METHODS
    # ==========================================================================
    def load_datatree(self):
        dir_name = QFileDialog.getExistingDirectory(self, "Select Campaign .zarr Directory", self.input_sim_folder.text())
        if dir_name:
            try:
                self.dtree = xr.open_datatree(dir_name, engine="zarr")
                self.loaded_zarr_lbl.setText(f"Loaded: {Path(dir_name).name}")
                self.loaded_zarr_lbl.setStyleSheet("color: #2DD4BF; font-size: 10.5pt; background: transparent;")
                self.mission_combo.clear()
                valid_missions = [name for name, node in self.dtree.children.items() if 'payload' in node.children]
                if valid_missions:
                    self.mission_combo.addItems(valid_missions)
                    self.log_output.append(self._format_log_html(f"[SUCCESS] Loaded DataTree. Missions: {valid_missions}"))
                else:
                    self.log_output.append(self._format_log_html("[ERROR] DataTree opened, but no 'payload' nodes found."))
            except Exception as e:
                self.log_output.append(self._format_log_html(f"[ERROR] Failed reading Zarr store: {str(e)}"))

    def update_sensor_list(self):
        self.sensor_combo.clear()
        mission_name = self.mission_combo.currentText()
        if not mission_name or self.dtree is None:
            return
        try:
            sensors = list(self.dtree[mission_name]['payload'].children.keys())
            if sensors:
                self.sensor_combo.addItems(sensors)
                self.log_output.append(self._format_log_html(f"[INFO] Mission '{mission_name}' sensors: {sensors}"))
        except Exception as e:
            self.log_output.append(self._format_log_html(f"[ERROR] Loading sensors: {str(e)}"))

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
            else:
                self.log_output.append(self._format_log_html(f"[ERROR] Sensor '{sensor_name}' lacks latitude/longitude."))
        except Exception as e:
            self.log_output.append(self._format_log_html(f"[ERROR] Loading parameters: {str(e)}"))

    def plot_sensor_parameter(self):
        if self.dtree is None:
            self.log_output.append(self._format_log_html("[ERROR] No DataTree loaded."))
            return
        mission_name = self.mission_combo.currentText()
        sensor_name = self.sensor_combo.currentText()
        param_name = self.param_combo.currentText()
        if not mission_name or not sensor_name or not param_name:
            self.log_output.append(self._format_log_html("[ERROR] Select a mission, sensor, and parameter."))
            return
        try:
            sensor_ds = self.dtree[mission_name]['payload'][sensor_name].ds
            lats = sensor_ds['latitude'].values
            lons = sensor_ds['longitude'].values
            values = sensor_ds[param_name].values

            sc = self.canvas.axes.scatter(
                lons, lats, c=values, cmap='viridis', s=20,
                transform=ccrs.PlateCarree(), label=f'{mission_name} / {sensor_name}: {param_name}', zorder=4
            )
            self.plotted_collections.append(sc)

            self.cbar_canvas.axes.clear()
            self.cbar_canvas.axes.set_visible(True)
            cb = self.cbar_canvas.fig.colorbar(sc, cax=self.cbar_canvas.axes, orientation='horizontal')
            cb.set_label(param_name, fontsize=9.5, color='#E2E8F0')
            cb.ax.tick_params(labelsize=8.5, colors='#CBD5E1')
            cb.outline.set_edgecolor('#475569')
            self.cbar_canvas.draw()

            self.canvas.axes.legend(
                loc='upper right', fontsize='medium',
                facecolor='#1E293B', edgecolor='#475569', labelcolor='#F8FAFC'
            )
            self.canvas.draw()
            self.log_output.append(self._format_log_html(f"[SUCCESS] Plotted {len(lats)} points for '{param_name}'."))
        except Exception as e:
            self.log_output.append(self._format_log_html(f"[ERROR] Plotting '{param_name}': {str(e)}"))

    def clear_map(self):
        self.canvas.axes.clear()
        self.canvas.init_map()
        self.canvas.draw()
        self.plotted_collections.clear()
        self.cbar_canvas.axes.clear()
        self.cbar_canvas.axes.set_visible(False)
        self.cbar_canvas.draw()
        self.log_output.append(self._format_log_html("[INFO] Cleared map and colorbar."))


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(MODERN_QSS)
    app.setWindowIcon(QIcon("docs/images/mammamia_logo.png"))

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()