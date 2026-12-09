"""Workspace support for the Mamma Mia Toolbox. Run this file instead of the original."""
import sys
import json
import re
from pathlib import Path

try:
    import tomllib                      # Python 3.11+
except ImportError:
    import tomli as tomllib

import xarray as xr
from PyQt6.QtWidgets import (QApplication, QLineEdit, QCheckBox, QPushButton, QLabel,
                             QHBoxLayout, QFileDialog, QInputDialog, QMessageBox,
                             QTableWidgetItem, QComboBox)
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
from PyQt6.QtCore import Qt

# Change this if your original script has a different file name
from mamma_mia.app import MainWindow, MODERN_QSS

STATE_FILE = "workspace.json"
SPEC = "specification."


def keys(section, mapping):
    """{'toml_key': 'widget_name'} -> {(section, toml_key): widget_name}"""
    return {(SPEC + section, k): v for k, v in mapping.items()}


# Settings shared by both TOML types
EXTENT = keys("environment.extent", {
    "geospatial_lat_max": "input_lat_max", "geospatial_lat_min": "input_lat_min",
    "geospatial_lon_max": "input_lon_max", "geospatial_lon_min": "input_lon_min",
    "geospatial_vertical_max": "input_vert_max",
    "time_coverage_start": "input_time_start", "time_coverage_end": "input_time_end"})

SIM = {**EXTENT, **keys("mission_parameters", {
    k: f"input_{k}" for k in ("mission_name", "description", "mission_type", "runtime",
                              "timedelta", "output_timedelta", "overwrite", "output_file")})}
for sec, p in (("sensors.adcp.u_velocity", "u"), ("sensors.adcp.v_velocity", "v"),
               ("sensors.echosounder.bathy", "depth")):
    SIM.update(keys(sec, {"source_id": f"input_{p}_source", "variable_name": f"input_{p}_var"}))
SIM.update(keys("kernel_parameters", {
    "mindepth": "input_mindepth", "driftdepth": "input_driftdepth", "maxdepth": "input_maxdepth",
    "vertical_speed": "input_v_speed", "cycletime": "input_cycletime",
    "drifttime": "input_drifttime", "Kh_zonal": "input_kh_zonal",
    "Kh_meridional": "input_kh_meridional", "dres": "input_dres"}))

PIPE = {**EXTENT, **keys("platform", {
    "type": "input_pipe_plat_type", "NMEA_coordinates": "input_pipe_nmea",
    "ascent_thresh": "input_pipe_ascent", "descent_thresh": "input_pipe_descent",
    "near_surface_thresh": "input_pipe_near_surface"})}
PIPE.update(keys("trajectory", {"path": "input_pipe_traj_path", "dimension": "input_pipe_traj_dim"}))
PIPE.update(keys("navigation", {
    "latitude": "input_pipe_nav_lat", "longitude": "input_pipe_nav_lon",
    "depth": "input_pipe_nav_depth", "time": "input_pipe_nav_time"}))
for sec, p in (("conservative_temperature", "temp"), ("absolute_salinity", "sal"), ("pressure", "pres")):
    PIPE.update(keys(f"sensors.ctd.{sec}", {k: f"input_ctd_{p}_{s}" for k, s in (
        ("source_id", "source"), ("variable_name", "var"), ("accuracy", "acc"),
        ("resolution", "res"), ("drift_per_month", "drift"), ("range", "range"),
        ("percent_errors", "pct"), ("noise_std", "noise"))}))

RUN_NAME = re.compile(r"^run_(\d+)$")
PATH_FIELDS = ("input_pipe_traj_path", "input_pipe_zarr", "input_pipeline_spec")


class WorkspaceWindow(MainWindow):
    def __init__(self):
        super().__init__()
        self._defaults = self._state()          # pristine values from the app code
        self.input_sim_folder.setReadOnly(True)

        row = QHBoxLayout()
        row.addStretch()
        for text, slot in (("New workspace…", self.new_workspace),
                           ("Open workspace…", self.open_workspace),
                           ("Save workspace", self.save_workspace)):
            btn = QPushButton(text)
            btn.clicked.connect(lambda _, f=slot: f())
            row.addWidget(btn)
        row.addStretch()
        self.workspace_lbl = QLabel()
        self.workspace_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        home = self.tabs.widget(0).layout()
        home.insertLayout(1, row)
        home.insertWidget(2, self.workspace_lbl)
        run_row = QHBoxLayout()
        run_row.addStretch()
        run_row.addWidget(QLabel("Run:"))
        self.run_combo = QComboBox()
        self.run_combo.setMinimumWidth(220)
        self.run_combo.activated.connect(self.switch_run)
        run_row.addWidget(self.run_combo)
        new_run_btn = QPushButton("New run")
        new_run_btn.clicked.connect(lambda _: self.new_run())
        run_row.addWidget(new_run_btn)
        run_row.addStretch()
        home.insertLayout(3, run_row)
        QShortcut(QKeySequence.StandardKey.Save, self, activated=self.save_workspace)
        self._open(self.default_path)
        self.tabs.currentChanged.connect(self._on_tab_changed)

    # ---------- workspace and runs ----------
    def _has_files(self, folder):
        return (folder / STATE_FILE).exists() or any(folder.glob("*.toml"))

    def _runs(self, root):
        found = [p for base in (root, root / "workspace") for p in base.glob("run_*")
                 if p.is_dir() and RUN_NAME.match(p.name)]
        return sorted(found, key=lambda p: int(RUN_NAME.match(p.name)[1]))

    def _open(self, folder):
        """Accepts a workspace folder, or a run folder inside one."""
        folder = Path(folder).resolve()
        if RUN_NAME.match(folder.name):
            root, run = folder.parent, folder
            if root.name == "workspace":
                root = root.parent
        else:
            runs = self._runs(folder)
            root = folder
            run = runs[-1] if runs else folder if self._has_files(folder) else folder / "run_001"
        self.workspace_root = root
        self._activate(run)
        self._refresh_runs()

    def _refresh_runs(self):
        root, current = self.workspace_root, Path(self.default_path)
        runs = self._runs(root)
        if self._has_files(root):           # older layout: files directly in the workspace
            runs.insert(0, root)
        if current not in runs:
            runs.append(current)
        self.run_combo.clear()
        for run in runs:
            label = "(workspace folder)" if run == root else run.relative_to(root).as_posix()
            self.run_combo.addItem(label, str(run))
        self.run_combo.setCurrentIndex(self.run_combo.findData(str(current)))
        self.workspace_lbl.setText(f"Current workspace: {root}")
        self.status_run_dir_lbl.setText(f"Run folder: {current}")

    def switch_run(self, index):
        run = Path(self.run_combo.itemData(index))
        if run != Path(self.default_path) and self._can_leave():
            self._activate(run)
        self._refresh_runs()

    def new_run(self):
        """Next run folder, starting from the settings currently on screen."""
        if not self._can_leave():
            return
        current = Path(self.default_path)
        base = current.parent if RUN_NAME.match(current.name) else self.workspace_root
        numbers = [int(RUN_NAME.match(p.name)[1]) for p in self._runs(self.workspace_root)]
        state = self._state()
        run = base / f"run_{max(numbers, default=0) + 1:03d}"
        self._activate(run)
        for name, value in state["fields"].items():
            if name not in ("input_sim_folder", *PATH_FIELDS):
                self._set(name, value)
        self._set_points(state["points"])
        self.redraw_release_points()
        self.status_points_lbl.setText(f"Release Points: {len(state['points'])}")
        self.save_workspace()
        self._refresh_runs()

    # ---------- state ----------
    def _fields(self):
        return {n: w for n, w in vars(self).items()
                if n.startswith("input_") and isinstance(w, (QLineEdit, QCheckBox))}

    def _set(self, name, value):
        widget = self._fields().get(name)
        if widget is None:
            return
        if isinstance(widget, QCheckBox):
            widget.setChecked(bool(value))
        else:
            widget.setText(", ".join(map(str, value)) if isinstance(value, list) else str(value))

    def _state(self):
        t = self.points_table
        return {
            "fields": {n: w.isChecked() if isinstance(w, QCheckBox) else w.text()
                       for n, w in self._fields().items()},
            "points": [[t.item(r, c).text() if t.item(r, c) else "" for c in range(3)]
                       for r in range(t.rowCount())],
        }

    def _set_points(self, points):
        self.points_table.setRowCount(len(points))
        for r, row in enumerate(points):
            for c, value in enumerate(row):
                self.points_table.setItem(r, c, QTableWidgetItem(str(value)))

    # ---------- switching ----------
    def _activate(self, folder):
        """Reset to defaults, then overlay whatever the folder contains."""
        folder = Path(folder)
        self.default_path = folder.as_posix()
        for name, value in self._defaults["fields"].items():
            self._set(name, value)
        self._set("input_sim_folder", self.default_path)
        self.sync_workspace_paths(self.default_path)
        self._set_points([])
        for box in (self.toml_editor, self.pipeline_toml_editor, self.sim_log_output,
                    self.pipeline_log_output, self.log_output):
            box.clear()
        self.dtree = None
        self.mission_combo.clear()
        self.loaded_zarr_lbl.setText("No dataset loaded")
        self.clear_map()

        if folder.is_dir():
            self._load_files(folder)

        self.redraw_release_points()
        self.status_points_lbl.setText(f"Release Points: {self.points_table.rowCount()}")
        self._saved = self._state()

    def _load_files(self, folder):
        # Oldest first, so the most recently modified file wins any conflict
        files = [*folder.glob("*.toml"), *folder.glob(STATE_FILE)]
        for path in sorted(files, key=lambda p: p.stat().st_mtime):
            try:
                if path.name == STATE_FILE:
                    self._apply_json(path)
                else:
                    self._apply_toml(path)
                self._log(f"[INFO] Loaded {path.name}")
            except Exception as e:
                self._log(f"[ERROR] Could not load {path.name}: {e}")

        # If the workspace was moved or copied, point at the local files
        for name in PATH_FIELDS:
            local = folder / Path(self._fields()[name].text()).name
            if local.exists():
                self._set(name, local.as_posix())

    def _apply_json(self, path):
        data = json.loads(path.read_text(encoding="utf-8"))
        for name, value in data.get("fields", {}).items():
            if name != "input_sim_folder":
                self._set(name, value)
        self._set_points(data.get("points", []))

    def _apply_toml(self, path):
        text = path.read_text(encoding="utf-8")
        spec = tomllib.loads(text).get("specification", {})
        if "mission_parameters" in spec:
            mapping, editor = SIM, self.toml_editor
            self._set("input_spec_filename", path.name)
        elif "platform" in spec:
            mapping, editor = PIPE, self.pipeline_toml_editor
            self._set("input_pipeline_spec", path.as_posix())
        else:
            return

        # Points first: the date fields recalculate coverage, which the file then overrides
        mp = spec.get("mission_parameters", {})
        points = [[f"{lat:.4f}", f"{lon:.4f}", str(t).replace("T", " ").replace("Z", "").replace("+00:00", "")]
                  for lat, lon, t in zip(mp.get("lat_ini", []), mp.get("lon_ini", []),
                                         mp.get("datetime_start", []))]
        if points:
            self._set_points(points)
            date, _, time = points[0][2].partition(" ")
            for name, value in zip(("input_year", "input_month", "input_day"), date.split("-")):
                self._set(name, value)
            self._set("input_time", time or "00:00:00")
        depths = mp.get("depth_ini", [])
        if depths:
            self._set("input_depth_ini", depths[:1] if len(set(depths)) == 1 else depths)

        for (section, key), name in mapping.items():
            node = {"specification": spec}
            for part in section.split("."):
                node = node.get(part, {})
            if key in node:
                value = node[key]
                self._set(name, Path(value).name if key == "output_file" else value)
        editor.setPlainText(text)

    def _autoload_campaign(self):
        """Open this run's campaign store, unless one is already loaded."""
        if self.dtree is not None:
            return
        run = Path(self.default_path)
        saved = self.input_pipe_zarr.text().strip()
        candidates = ([Path(saved)] if saved else []) + sorted(run.glob("*.zarr"))
        for store in dict.fromkeys(candidates):
            if not store.is_dir():
                continue
            try:
                tree = xr.open_datatree(store, engine="zarr")
                missions = [n for n, node in tree.children.items() if "payload" in node.children]
            except Exception as e:
                self._log(f"[INFO] Skipped {store.name}: {e}")
                continue
            if missions:
                self.dtree = tree
                self.mission_combo.clear()
                self.mission_combo.addItems(missions)
                self.loaded_zarr_lbl.setText(f"Loaded: {store.name}")
                self._log(f"[SUCCESS] Opened {store.name}")
                return
        self._log("[INFO] No campaign store found for this run. Use Open Campaign to pick one.")

    def _on_tab_changed(self, index):
        if index == 4:      # Payload Viewer
            self._autoload_campaign()

    def on_pipeline_finished(self, success, summary_msg):
        if success:         # drop any old data so the new output is read
            self.dtree = None
            self.mission_combo.clear()
            self.loaded_zarr_lbl.setText("No dataset loaded")
            self.clear_map()
        super().on_pipeline_finished(success, summary_msg)
        if success:
            self._on_tab_changed(self.tabs.currentIndex())

    def _log(self, message):
        self.log_output.append(self._format_log_html(message))

    # ---------- actions ----------
    def _can_leave(self):
        if any(t is not None and t.isRunning() for t in (self.sim_thread, self.pipeline_thread)):
            QMessageBox.warning(self, "Run in progress", "Wait for the current run to finish.")
            return False
        if self._state() == self._saved:
            return True
        B = QMessageBox.StandardButton
        answer = QMessageBox.question(self, "Unsaved changes", "Save changes to this workspace?",
                                      B.Save | B.Discard | B.Cancel)
        if answer == B.Save:
            return self.save_workspace()
        return answer == B.Discard

    def new_workspace(self):
        if not self._can_leave():
            return
        parent = QFileDialog.getExistingDirectory(self, "Choose where to create the workspace", "./workspace")
        if not parent:
            return
        suggestion = "my_workspace"
        name, ok = QInputDialog.getText(self, "New workspace", "Workspace name:", text=suggestion)
        if not ok or not name.strip() or RUN_NAME.match(name.strip()):
            return
        folder = Path(parent) / name.strip()
        if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
            QMessageBox.warning(self, "Already exists", "That name is in use. Use Open workspace instead.")
            return
        self._open(folder)
        self.save_workspace()
        self._refresh_runs()

    def open_workspace(self):
        if not self._can_leave():
            return
        folder = QFileDialog.getExistingDirectory(self, "Open workspace", "./workspace")
        if folder:
            self._open(folder)
            self.status_bar.showMessage(f"Opened workspace: {folder}", 5000)

    def save_workspace(self):
        try:
            folder = Path(self.default_path)
            folder.mkdir(parents=True, exist_ok=True)
            state = self._state()
            (folder / STATE_FILE).write_text(json.dumps(state, indent=2), encoding="utf-8")
        except OSError as e:
            QMessageBox.critical(self, "Save failed", str(e))
            return False
        self._saved = state
        self.status_bar.showMessage("Workspace saved.", 3000)
        return True

    # ---------- hooks into the original app ----------
    def browse_sim_folder(self):
        self.open_workspace()

    def run_simulation_thread(self):
        if self.save_workspace():
            super().run_simulation_thread()

    def run_pipeline_thread(self):
        if self.save_workspace():
            super().run_pipeline_thread()

    def closeEvent(self, event):
        event.accept() if self._can_leave() else event.ignore()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(MODERN_QSS)
    app.setWindowIcon(QIcon("docs/images/mammamia_logo.png"))
    window = WorkspaceWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()