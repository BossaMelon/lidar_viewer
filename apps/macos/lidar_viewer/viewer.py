from __future__ import annotations

import signal
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from time import perf_counter

import numpy as np

from lidar_viewer.point_cloud import PointCloud
from lidar_viewer.pcd_writer import write_binary_pcd

try:
    from PyQt5.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, pyqtSignal
    from PyQt5.QtGui import QColor, QKeySequence, QPainter, QPen
    from PyQt5.QtWidgets import (
        QAbstractItemView,
        QApplication,
        QComboBox,
        QDialog,
        QDoubleSpinBox,
        QFormLayout,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QPushButton,
        QRubberBand,
        QShortcut,
        QTableWidget,
        QTableWidgetItem,
        QVBoxLayout,
        QWidget,
    )
except ModuleNotFoundError as exc:  # pragma: no cover - exercised through CLI tests.
    raise RuntimeError("lidar-viewer requires PyQt5") from exc


_GL = None
_SELECTION_GL_VIEW_WIDGET_CLASS = None


DEFAULT_POINT_COLOR = (1.0, 1.0, 1.0, 1.0)

COLOR_MODES = ("solid", "gray", "jet", "turbo", "viridis", "plasma", "inferno", "hot", "cool", "red_blue")

COLOR_GRADIENTS = {
    "turbo": (
        (0.18995, 0.07176, 0.23217),
        (0.27628, 0.42118, 0.89123),
        (0.15844, 0.73551, 0.92305),
        (0.23874, 0.87998, 0.42617),
        (0.83151, 0.78464, 0.06496),
        (0.98527, 0.47031, 0.02587),
        (0.47960, 0.01583, 0.01055),
    ),
    "viridis": (
        (0.26700, 0.00487, 0.32942),
        (0.22974, 0.32236, 0.54571),
        (0.12757, 0.56695, 0.55056),
        (0.36921, 0.78889, 0.38291),
        (0.99325, 0.90616, 0.14394),
    ),
    "plasma": (
        (0.05038, 0.02980, 0.52798),
        (0.49488, 0.01199, 0.65786),
        (0.79822, 0.28020, 0.46954),
        (0.97342, 0.58576, 0.25154),
        (0.94002, 0.97516, 0.13133),
    ),
    "inferno": (
        (0.00146, 0.00047, 0.01387),
        (0.25823, 0.03857, 0.40648),
        (0.57830, 0.14804, 0.40441),
        (0.86501, 0.31682, 0.22606),
        (0.98705, 0.99144, 0.74950),
    ),
    "hot": (
        (0.0, 0.0, 0.0),
        (0.75, 0.0, 0.0),
        (1.0, 0.55, 0.0),
        (1.0, 1.0, 0.0),
        (1.0, 1.0, 1.0),
    ),
    "cool": (
        (0.0, 1.0, 1.0),
        (0.5, 0.5, 1.0),
        (1.0, 0.0, 1.0),
    ),
    "red_blue": (
        (0.0, 0.1, 0.8),
        (1.0, 1.0, 1.0),
        (0.8, 0.0, 0.0),
    ),
}


@dataclass(frozen=True)
class ViewerOptions:
    fps: int = 20
    point_size: float = 2.0
    max_points: int | None = None
    duration_seconds: float | None = None


class RollingFrameRate:
    def __init__(self, window_seconds: float = 1.0) -> None:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be greater than zero")
        self.window_seconds = window_seconds
        self.frame_times: deque[float] = deque()

    def update(self, frame_time: float) -> float | None:
        self.frame_times.append(frame_time)
        while len(self.frame_times) > 1 and frame_time - self.frame_times[0] > self.window_seconds:
            self.frame_times.popleft()
        if len(self.frame_times) < 2:
            return None
        elapsed = self.frame_times[-1] - self.frame_times[0]
        if elapsed <= 0:
            return None
        return (len(self.frame_times) - 1) / elapsed


def _format_live_status(fps: float | None, stats: dict) -> str:
    fps_text = "--" if fps is None else f"{fps:.1f}"
    slot_text = ""
    if int(stats.get("latest_frame_slots", 0)):
        slot_text = f" | Slots: {int(stats['latest_frame_slots']):,}"
    text = (
        f"FPS: {fps_text}"
        f" | Points: {int(stats.get('latest_frame_points', 0)):,}"
        f"{slot_text}"
        f" | Packets: {int(stats.get('received_packets', 0)):,}\n"
        f"Seq gaps: {int(stats.get('sequence_gaps', 0)):,}"
        f" | Dropped scans: {int(stats.get('dropped_incomplete_frames', 0)):,}"
        f" | Parse errors: {int(stats.get('parse_errors', 0)):,}"
        f" | UI replaced: {int(stats.get('replaced_display_frames', 0)):,}"
    )
    runtime_error = stats.get("runtime_error")
    if runtime_error:
        text = f"{text}\nRuntime error: {runtime_error}"
    return text


def run_live_lidar_viewer(frame_source, options: ViewerOptions) -> int:
    if options.duration_seconds is not None and options.duration_seconds <= 0:
        raise ValueError("duration_seconds must be greater than zero")
    app = QApplication.instance()
    if app is None:
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
        app = QApplication([])
    _install_sigint_handler(app)
    viewer = LiveViewer(options, frame_source)
    _activate_live_viewer(viewer, frame_source)
    if options.duration_seconds is not None:
        def auto_close() -> None:
            app.closeAllWindows()
            app.quit()

        QTimer.singleShot(max(1, round(options.duration_seconds * 1000)), auto_close)
    try:
        exit_code = app.exec_()
    finally:
        frame_source.stop()
    runtime_error = getattr(viewer, "runtime_error", None)
    if not runtime_error and hasattr(frame_source, "stats"):
        runtime_error = frame_source.stats().get("runtime_error")
    if runtime_error:
        raise RuntimeError(f"ET30X runtime failed: {runtime_error}")
    return 130 if getattr(app, "_viewer_interrupted", False) else exit_code


def _activate_live_viewer(viewer, frame_source) -> None:
    viewer.show()
    frame_source.start()


def _install_sigint_handler(app: QApplication) -> None:
    app._viewer_interrupted = False

    def handle_sigint(_signum, _frame) -> None:
        app._viewer_interrupted = True
        app.closeAllWindows()
        app.quit()

    signal.signal(signal.SIGINT, handle_sigint)
    timer = QTimer(app)
    timer.timeout.connect(lambda: None)
    timer.start(100)
    app._viewer_sigint_timer = timer


class LiveViewer(QMainWindow):
    dump_finished = pyqtSignal(object, object)

    def __init__(self, options: ViewerOptions, frame_source) -> None:
        super().__init__()
        self.options = options
        self.frame_source = frame_source
        self.live_camera_fitted = False
        self.live_camera_distance = 0.0
        self.current_point_cloud: PointCloud | None = None
        self.visible_points = np.empty(0)
        self.visible_xyz = np.empty((0, 3), dtype=np.float32)
        self.pointcloud_config = {
            "size": self.options.point_size,
            "active_field": "",
            "color_mode": "solid",
            "color_min": None,
            "color_max": None,
            "filter": "",
        }
        self.gl_view = None
        self.fps_label = None
        self.color_legend = None
        self.fps_meter = RollingFrameRate()
        self.actual_fps: float | None = None
        self.runtime_error: str | None = None
        self.info_visible = True
        self.scatter_item = None
        self.child_windows: list[QDialog] = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll_live_frame)
        self.shortcuts: list[QShortcut] = []
        self.dump_root = _default_dump_root()
        self.dump_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pcd-dump")
        self.dump_in_progress = False
        self.dump_status = ""
        self.dump_closing = False
        self.dump_finished.connect(self._finish_dump)

        self.setWindowTitle("Lidar Viewer")
        self.resize(1400, 850)
        self._init_gl_ui()
        self._init_shortcuts()
        self.timer.start(int(1000 / max(1, self.options.fps)))

    def _init_gl_ui(self) -> None:
        gl = _load_gl()
        view_class = _selection_gl_view_widget_class()
        self.gl_view = view_class(self)
        self.gl_view.setCameraPosition(distance=100, elevation=70, azimuth=-90)
        self.gl_view.setBackgroundColor("k")
        for axis_item in _axis_items(gl):
            self.gl_view.addItem(axis_item)
        self.scatter_item = gl.GLScatterPlotItem()
        self.gl_view.addItem(self.scatter_item)
        self.setCentralWidget(self.gl_view)
        self._init_fps_label()
        self._init_color_legend()
        self._load_initial_frame()

    def _init_fps_label(self) -> None:
        self.fps_label = QLabel(self.gl_view)
        self.fps_label.setStyleSheet(
            "QLabel { color: white; background-color: rgba(0, 0, 0, 150); padding: 3px 7px; font-weight: 600; }"
        )
        self.fps_label.setText("FPS: --")
        self.fps_label.adjustSize()
        self._position_fps_label()
        self.fps_label.show()

    def _init_color_legend(self) -> None:
        self.color_legend = ColorLegendWidget(self.gl_view)
        self.color_legend.hide()
        self._position_color_legend()

    def _position_fps_label(self) -> None:
        if self.fps_label is None or self.gl_view is None:
            return
        self.fps_label.adjustSize()
        self.fps_label.move(max(8, self.gl_view.width() - self.fps_label.width() - 12), 12)

    def _position_color_legend(self) -> None:
        if self.color_legend is None or self.gl_view is None:
            return
        self.color_legend.move(max(1, self.gl_view.width() - self.color_legend.width() - 1), max(44, self.gl_view.height() - self.color_legend.height() - 4))

    def _init_shortcuts(self) -> None:
        self.shortcuts.extend(_close_shortcuts(self, self.close))
        self.close_key_filter = _CloseKeyFilter(self.close, self)
        self.installEventFilter(self.close_key_filter)
        self.gl_view.installEventFilter(self.close_key_filter)
        for key, callback in (
            ("c", self._show_config),
            ("+", lambda: self._adjust_point_size(0.5)),
            ("=", lambda: self._adjust_point_size(0.5)),
            ("-", lambda: self._adjust_point_size(-0.5)),
            ("r", self._reset_view),
            ("i", self._toggle_info),
            ("Space", self._toggle_playback),
            ("d", self._dump_current_frame),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.WindowShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)

    def _adjust_point_size(self, delta: float) -> None:
        point_size = max(0.5, float(self.pointcloud_config["size"]) + delta)
        self._apply_config({"pointcloud_only": {**self.pointcloud_config, "size": point_size}})

    def _reset_view(self) -> None:
        self.gl_view.setCameraPosition(distance=10, elevation=70, azimuth=-90)

    def _toggle_info(self) -> None:
        self.info_visible = not self.info_visible
        if not self.info_visible:
            self.fps_label.hide()
            self.color_legend.hide()
            return
        self.fps_label.show()
        self._render_current_frame()

    def _toggle_playback(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            return
        self.timer.start(int(1000 / max(1, self.options.fps)))

    def _dump_current_frame(self) -> None:
        if self.dump_in_progress:
            self._set_dump_status("Dump busy")
            return
        if self.current_point_cloud is None or len(self.current_point_cloud.points) == 0:
            self._set_dump_status("No point cloud to dump")
            return

        snapshot = self.current_point_cloud.points.copy()
        path = _next_dump_path(self.dump_root)
        self.dump_in_progress = True
        self._set_dump_status(f"Dumping {path.name}...")
        future = self.dump_executor.submit(write_binary_pcd, path, snapshot)
        future.add_done_callback(lambda completed: self._emit_dump_result(path, completed))

    def _emit_dump_result(self, path: Path, future: Future) -> None:
        if self.dump_closing:
            return
        try:
            self.dump_finished.emit(path, future.exception())
        except RuntimeError:
            pass

    def _finish_dump(self, path: Path, error: BaseException | None) -> None:
        self.dump_in_progress = False
        if error is None:
            self._set_dump_status(f"Saved {path.name}")
        else:
            self._set_dump_status(f"Dump failed: {error}")

    def _set_dump_status(self, status: str) -> None:
        self.dump_status = status
        self._set_fps_text(self.actual_fps)

    def _load_initial_frame(self) -> None:
        self.current_point_cloud = _empty_point_cloud()
        self._render_current_frame()

    def _show_config(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Lidar Viewer Settings")
        dialog.setModal(False)
        dialog.shortcuts = _close_shortcuts(dialog, dialog.close)
        close_filter = _CloseKeyFilter(dialog.close, dialog)
        dialog.installEventFilter(close_filter)
        dialog.close_key_filter = close_filter

        current = dict(self.pointcloud_config)
        original_config = dict(self.pointcloud_config)
        scalar_fields = _scalar_fields(
            self.current_point_cloud.points if self.current_point_cloud is not None else self.visible_points
        )

        size_input = QDoubleSpinBox()
        size_input.setRange(0.1, 50.0)
        size_input.setSingleStep(0.5)
        size_input.setValue(float(current["size"]))

        field_input = QComboBox()
        field_input.addItem("")
        field_input.addItems(scalar_fields)
        if str(current["active_field"]) in scalar_fields:
            field_input.setCurrentText(str(current["active_field"]))

        mode_input = QComboBox()
        mode_input.addItems(COLOR_MODES)
        mode_input.setCurrentText(str(current["color_mode"]))

        filter_input = QLineEdit()
        filter_input.setText(str(current["filter"]))
        filter_input.installEventFilter(close_filter)

        range_label = QLabel()
        histogram = HistogramRangeWidget()
        dialog_width = max(520, int(self.width() * 0.42))
        dialog_height = max(360, int(self.height() * 0.42))
        histogram.setFixedWidth(max(420, int(dialog_width * 0.78)))
        range_label.setFixedWidth(histogram.width())

        def current_field_values() -> np.ndarray:
            points = self.current_point_cloud.points if self.current_point_cloud is not None else self.visible_points
            field = field_input.currentText()
            if not field:
                return np.empty(0)
            return _numeric_field_values(points, field)

        def update_range_label(start: float | None, end: float | None) -> None:
            if start is None or end is None:
                range_label.setText("range: --")
                return
            range_label.setText(f"range: {_format_scalar_value(start)} .. {_format_scalar_value(end)}")

        def preview_config() -> dict[str, object]:
            field = field_input.currentText()
            start, end = histogram.selected_range()
            config = dict(original_config)
            config.update(
                {
                    "size": size_input.value(),
                    "active_field": field,
                    "color_mode": mode_input.currentText(),
                    "color_min": start if field else None,
                    "color_max": end if field else None,
                }
            )
            return config

        def apply_preview() -> None:
            old_config = self.pointcloud_config
            self.pointcloud_config = preview_config()
            try:
                self._render_current_frame()
            except Exception:
                self.pointcloud_config = old_config
                self._render_current_frame()
                raise

        def update_histogram(reset_range: bool) -> None:
            values = current_field_values()
            if reset_range or histogram.start_value is None or histogram.end_value is None:
                start, end = _finite_range(values)
            else:
                start, end = histogram.start_value, histogram.end_value
            if not reset_range:
                start = _optional_config_float(current.get("color_min"), start)
                end = _optional_config_float(current.get("color_max"), end)
            histogram.set_values(values, start, end)
            update_range_label(histogram.start_value, histogram.end_value)
            apply_preview()

        def update_range_and_preview(start: float | None, end: float | None) -> None:
            update_range_label(start, end)
            apply_preview()

        histogram.range_changed.connect(update_range_and_preview)
        field_input.currentTextChanged.connect(lambda _text: update_histogram(True))
        mode_input.currentTextChanged.connect(lambda _text: apply_preview())
        size_input.valueChanged.connect(lambda _value: apply_preview())
        update_histogram(False)

        save_button = QPushButton("Save")
        cancel_button = QPushButton("Cancel")

        def save_and_close() -> None:
            field = field_input.currentText()
            start, end = histogram.selected_range()
            try:
                self._apply_config(
                    {
                        "pointcloud_only": {
                            "size": size_input.value(),
                            "active_field": field,
                            "color_mode": mode_input.currentText(),
                            "color_min": start if field else None,
                            "color_max": end if field else None,
                            "filter": filter_input.text(),
                        }
                    }
                )
            except (TypeError, ValueError) as exc:
                QMessageBox.critical(dialog, "Invalid Config", str(exc))
                return
            dialog.accept()

        save_button.clicked.connect(save_and_close)
        cancel_button.clicked.connect(dialog.reject)
        dialog.rejected.connect(lambda: self._restore_config(original_config))

        button_layout = QHBoxLayout()
        button_layout.addStretch(1)
        button_layout.addWidget(save_button)
        button_layout.addWidget(cancel_button)

        form_layout = QFormLayout()
        form_layout.addRow("size", size_input)
        form_layout.addRow("active field", field_input)
        form_layout.addRow("color mode", mode_input)
        form_layout.addRow("filter", filter_input)

        mapping_label = QLabel("mapping")
        mapping_label.setFixedWidth(92)
        mapping_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        mapping_layout = QHBoxLayout()
        mapping_layout.addStretch(1)
        mapping_layout.addWidget(mapping_label)
        mapping_layout.addWidget(range_label)
        mapping_layout.addStretch(1)

        histogram_layout = QHBoxLayout()
        histogram_layout.addStretch(1)
        histogram_layout.addWidget(histogram)
        histogram_layout.addStretch(1)

        layout = QVBoxLayout()
        layout.setSpacing(14)
        layout.setContentsMargins(28, 22, 28, 18)
        layout.addLayout(form_layout)
        layout.addLayout(mapping_layout)
        layout.addLayout(histogram_layout)
        layout.addLayout(button_layout)
        layout.setStretch(0, 0)
        layout.setStretch(1, 0)
        layout.setStretch(2, 0)
        dialog.setLayout(layout)
        dialog.setMinimumSize(520, 360)
        dialog.resize(dialog_width, dialog_height)
        self._show_child_window(dialog)

    def _restore_config(self, config: dict[str, object]) -> None:
        self.pointcloud_config = config
        self._render_current_frame()

    def _forget_child_window(self, dialog: QDialog) -> None:
        if dialog in self.child_windows:
            self.child_windows.remove(dialog)

    def _show_child_window(self, dialog: QDialog) -> None:
        dialog.setWindowFlag(Qt.Tool, True)
        dialog.finished.connect(lambda _result: self._forget_child_window(dialog))
        self.child_windows.append(dialog)
        dialog.show()
        dialog.raise_()

    def _raise_child_windows(self) -> None:
        for dialog in list(self.child_windows):
            if dialog.isVisible():
                dialog.raise_()

    def _apply_config(self, config: dict[str, object]) -> None:
        unknown = sorted(set(config) - {"pointcloud_only"})
        if unknown:
            raise ValueError(f"Unknown config keys: {', '.join(unknown)}")
        pointcloud_config = config.get("pointcloud_only")
        if not isinstance(pointcloud_config, dict):
            raise ValueError("pointcloud_only must be an object")
        unknown_pointcloud_keys = sorted(set(pointcloud_config) - set(self.pointcloud_config))
        if unknown_pointcloud_keys:
            raise ValueError(f"Unknown pointcloud_only keys: {', '.join(unknown_pointcloud_keys)}")

        active_field = str(pointcloud_config.get("active_field", self.pointcloud_config["active_field"]))
        color_mode = str(pointcloud_config.get("color_mode", self.pointcloud_config["color_mode"]))
        if color_mode not in COLOR_MODES:
            raise ValueError(f"pointcloud_only.color_mode must be one of: {', '.join(COLOR_MODES)}")
        if (
            active_field
            and self.current_point_cloud is not None
            and active_field not in _scalar_fields(self.current_point_cloud.points)
        ):
            raise ValueError(
                "pointcloud_only.active_field must be one of: "
                f"{', '.join(_scalar_fields(self.current_point_cloud.points))}"
            )

        point_size = float(pointcloud_config.get("size", self.pointcloud_config["size"]))
        if point_size <= 0:
            raise ValueError("pointcloud_only.size must be greater than 0")
        color_min = _optional_config_float(pointcloud_config.get("color_min"), None)
        color_max = _optional_config_float(pointcloud_config.get("color_max"), None)
        if color_min is not None and color_max is not None and color_min >= color_max:
            raise ValueError("pointcloud_only.color_min must be less than color_max")
        point_filter = str(pointcloud_config.get("filter", self.pointcloud_config["filter"]))

        was_playing = self.timer.isActive()
        if was_playing:
            self.timer.stop()
        old_config = self.pointcloud_config
        old_options = self.options
        self.pointcloud_config = {
            "size": point_size,
            "active_field": active_field,
            "color_mode": color_mode,
            "color_min": color_min,
            "color_max": color_max,
            "filter": point_filter,
        }
        self.options = replace(
            self.options,
            point_size=point_size,
        )
        try:
            self._render_current_frame()
        except Exception:
            self.pointcloud_config = old_config
            self.options = old_options
            self._render_current_frame()
            raise
        if was_playing:
            self.timer.start(int(1000 / max(1, self.options.fps)))

    def _render_current_frame(self) -> None:
        if self.current_point_cloud is None:
            return
        points = self.current_point_cloud.points
        if not {"x", "y", "z"}.issubset(points.dtype.names or ()):
            self.visible_points = np.empty(0)
            self.visible_xyz = np.empty((0, 3), dtype=np.float32)
            self.scatter_item.setData(pos=self.visible_xyz)
            self._update_color_legend(np.empty(0, dtype=points.dtype))
            return

        points = _filter_points(points, str(self.pointcloud_config.get("filter", "")))
        points = self._limited_points(points)
        self.visible_points = points
        self.visible_xyz = _xyz_points(points)
        self.scatter_item.setData(
            pos=self.visible_xyz,
            size=float(self.pointcloud_config.get("size", self.options.point_size)),
            color=_point_colors(points, self.pointcloud_config),
            pxMode=True,
        )
        self._update_color_legend(points)

    def _update_color_legend(self, points: np.ndarray) -> None:
        if self.color_legend is None:
            return
        if not self.info_visible:
            self.color_legend.hide()
            return
        field = str(self.pointcloud_config.get("active_field", ""))
        mode = str(self.pointcloud_config.get("color_mode", "solid"))
        if not field or mode == "solid":
            self.color_legend.hide()
            return
        values = _numeric_field_values(points, field)
        fallback_min, fallback_max = _finite_range(values)
        if fallback_min is None or fallback_max is None:
            self.color_legend.hide()
            return
        color_min = _optional_config_float(self.pointcloud_config.get("color_min"), fallback_min)
        color_max = _optional_config_float(self.pointcloud_config.get("color_max"), fallback_max)
        if color_min is None or color_max is None or color_min >= color_max:
            self.color_legend.hide()
            return
        legend_field = "timestamp offset (s)" if field == "timestamp" else field
        self.color_legend.set_mapping(legend_field, mode, color_min, color_max)
        self._position_color_legend()
        self.color_legend.show()

    def _update_actual_fps(self) -> None:
        self.actual_fps = self.fps_meter.update(perf_counter())
        self._set_fps_text(self.actual_fps)

    def _set_fps_text(self, fps: float | None) -> None:
        if self.fps_label is None:
            return
        if hasattr(self.frame_source, "stats"):
            text = _format_live_status(fps, self.frame_source.stats())
        else:
            text = "FPS: --" if fps is None else f"FPS: {fps:.1f}"
        dump_status = getattr(self, "dump_status", "")
        if dump_status:
            text = f"{text}\n{dump_status}"
        self.fps_label.setText(text)
        self._position_fps_label()
        if self.info_visible:
            self.fps_label.show()
        else:
            self.fps_label.hide()

    def _limited_points(self, points: np.ndarray) -> np.ndarray:
        if self.options.max_points is None:
            return points
        max_points = int(self.options.max_points)
        if len(points) <= max_points:
            return points
        indexes = np.linspace(0, len(points) - 1, max_points, dtype=np.int64)
        return points[indexes]

    def keyPressEvent(self, event) -> None:
        if _is_close_key_event(event):
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        self.dump_closing = True
        self.dump_executor.shutdown(wait=False, cancel_futures=True)
        super().closeEvent(event)

    def _poll_live_frame(self) -> None:
        if hasattr(self.frame_source, "stats"):
            runtime_error = self.frame_source.stats().get("runtime_error")
            if runtime_error:
                self.runtime_error = str(runtime_error)
                self.timer.stop()
                self._set_fps_text(self.actual_fps)
                app = QApplication.instance()
                if app is not None:
                    app.exit(1)
                return
        point_cloud = self.frame_source.latest_frame()
        if point_cloud is None:
            return
        self.current_point_cloud = point_cloud
        self._render_current_frame()
        if len(self.visible_xyz) and not self.live_camera_fitted:
            camera_distance = _live_camera_distance(self.visible_xyz)
            self.gl_view.setCameraPosition(distance=camera_distance)
            self.live_camera_distance = camera_distance
            self.live_camera_fitted = True
        self._update_actual_fps()

    def handle_select(self, rect: QRect) -> None:
        if self.timer.isActive() or self.visible_xyz.size == 0:
            return
        mask = self._screen_selection_mask(rect)
        selected_points = self.visible_points[mask]
        if len(selected_points) == 0:
            return
        self.pointcloud_inspect_window("Point Inspect", selected_points)

    def pointcloud_inspect_window(self, title: str, points: np.ndarray) -> None:
        field_names = list(points.dtype.names or ())
        point_num = len(points)
        if point_num == 0 or not field_names:
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setModal(False)
        dialog.shortcuts = _close_shortcuts(dialog, dialog.close)
        close_filter = _CloseKeyFilter(dialog.close, dialog)
        dialog.installEventFilter(close_filter)
        dialog.close_key_filter = close_filter

        table = QTableWidget()
        table.installEventFilter(close_filter)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setRowCount(point_num)
        table.setColumnCount(len(field_names))
        table.setHorizontalHeaderLabels(field_names)

        for row, row_data in enumerate(points):
            for col, value in enumerate(row_data):
                table.setItem(row, col, QTableWidgetItem(_format_table_value(value, field_names[col])))

        table.resizeColumnsToContents()
        table.resizeRowsToContents()

        layout = QVBoxLayout()
        layout.addWidget(table)
        dialog.setLayout(layout)
        inspect_width, inspect_height = self._inspect_window_size(table)
        dialog.resize(inspect_width, inspect_height)
        self._show_child_window(dialog)

    def _inspect_window_size(self, table: QTableWidget) -> tuple[int, int]:
        margins = table.contentsMargins()
        content_width = table.verticalHeader().width() + table.horizontalHeader().length()
        content_width += margins.left() + margins.right() + table.frameWidth() * 2 + 36
        content_height = table.horizontalHeader().height()
        content_height += min(table.verticalHeader().length(), max(240, int(self.height() * 0.55)))
        content_height += margins.top() + margins.bottom() + table.frameWidth() * 2 + 52

        screen = QApplication.screenAt(self.mapToGlobal(self.rect().center()))
        if screen is None:
            screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen is not None else self.geometry()

        min_width = min(420, max(320, int(available.width() * 0.5)))
        max_width = max(min_width, min(int(self.width() * 0.85), int(available.width() * 0.9)))
        max_height = max(360, min(int(self.height() * 0.8), int(available.height() * 0.85)))
        width = max(min_width, min(content_width, max_width))
        height = max(320, min(content_height, max_height))
        return width, height

    def _screen_selection_mask(self, rect: QRect) -> np.ndarray:
        matrix = _matrix_to_numpy(self.gl_view.projectionMatrix() * self.gl_view.viewMatrix())
        points = np.ones((len(self.visible_xyz), 4), dtype=np.float32)
        points[:, :3] = self.visible_xyz
        clip = points @ matrix.T
        w = clip[:, 3]
        valid = np.abs(w) > 1e-6

        ndc = np.zeros((len(points), 3), dtype=np.float32)
        ndc[valid] = clip[valid, :3] / w[valid, None]
        valid &= (ndc[:, 2] >= -1.0) & (ndc[:, 2] <= 1.0)

        x = (ndc[:, 0] + 1.0) * 0.5 * self.gl_view.width()
        y = (1.0 - ndc[:, 1]) * 0.5 * self.gl_view.height()
        return valid & (x >= rect.left()) & (x <= rect.right()) & (y >= rect.top()) & (y <= rect.bottom())


def _selection_gl_view_widget_class():
    global _SELECTION_GL_VIEW_WIDGET_CLASS
    if _SELECTION_GL_VIEW_WIDGET_CLASS is not None:
        return _SELECTION_GL_VIEW_WIDGET_CLASS

    gl = _load_gl()

    class SelectionGLViewWidget(gl.GLViewWidget):
        def __init__(self, viewer: LiveViewer) -> None:
            super().__init__()
            self.viewer = viewer
            self.setMouseTracking(True)
            self.drag_start_pos_windows: QPoint | None = None
            self.current_pos: QPoint | None = None
            self.rubber_band = QRubberBand(QRubberBand.Rectangle, self)

        def mousePressEvent(self, event) -> None:
            if self._can_select(event):
                self.drag_start_pos_windows = event.pos()
                self.current_pos = event.pos()
                self.rubber_band.setGeometry(QRect(self.drag_start_pos_windows, self.current_pos).normalized())
                self.rubber_band.show()
                event.accept()
                return
            super().mousePressEvent(event)
            self.viewer._raise_child_windows()

        def mouseMoveEvent(self, event) -> None:
            if self.drag_start_pos_windows:
                self.current_pos = event.pos()
                self.rubber_band.setGeometry(QRect(self.drag_start_pos_windows, self.current_pos).normalized())
                event.accept()
                return
            super().mouseMoveEvent(event)
            self.viewer._raise_child_windows()

        def mouseReleaseEvent(self, event) -> None:
            if event.button() == Qt.RightButton and self.drag_start_pos_windows:
                rect = QRect(self.drag_start_pos_windows, event.pos()).normalized()
                self.drag_start_pos_windows = None
                self.current_pos = None
                self.rubber_band.hide()
                if rect.width() >= 3 and rect.height() >= 3:
                    self.viewer.handle_select(rect)
                    self.viewer._raise_child_windows()
                event.accept()
                return
            super().mouseReleaseEvent(event)
            self.viewer._raise_child_windows()

        def wheelEvent(self, event) -> None:
            super().wheelEvent(event)
            self.viewer._raise_child_windows()

        def resizeEvent(self, event) -> None:
            super().resizeEvent(event)
            self.viewer._position_fps_label()
            self.viewer._position_color_legend()

        def _can_select(self, event) -> bool:
            return event.button() == Qt.RightButton and not self.viewer.timer.isActive()

    _SELECTION_GL_VIEW_WIDGET_CLASS = SelectionGLViewWidget
    return _SELECTION_GL_VIEW_WIDGET_CLASS


def _empty_point_cloud() -> PointCloud:
    points = np.empty(
        0,
        dtype=np.dtype(
            [
                ("x", np.float32),
                ("y", np.float32),
                ("z", np.float32),
                ("intensity", np.uint8),
                ("timestamp", np.float64),
                ("ring", np.uint16),
                ("distance", np.float32),
                ("azimuth", np.float32),
                ("elevation", np.float32),
            ]
        ),
    )
    return PointCloud(points)


def _default_dump_root() -> Path:
    return Path.cwd() / "pcd_dumps"


def _next_dump_path(root: Path, now: datetime | None = None) -> Path:
    timestamp = now or datetime.now()
    milliseconds = timestamp.microsecond // 1000
    stem = f"{timestamp:%Y%m%d_%H%M%S}_{milliseconds:03d}"
    candidate = root / f"{stem}.pcd"
    suffix = 1
    while candidate.exists():
        candidate = root / f"{stem}_{suffix}.pcd"
        suffix += 1
    return candidate


def _xyz_points(points: np.ndarray) -> np.ndarray:
    xyz = np.empty((len(points), 3), dtype=np.float32)
    xyz[:, 0] = points["x"]
    xyz[:, 1] = points["y"]
    xyz[:, 2] = points["z"]
    return xyz


def _live_camera_distance(xyz: np.ndarray) -> float:
    if len(xyz) == 0:
        return 5.0
    finite_xyz = xyz[np.all(np.isfinite(xyz), axis=1)]
    if len(finite_xyz) == 0:
        return 5.0
    radii = np.linalg.norm(finite_xyz, axis=1)
    return max(5.0, float(np.percentile(radii, 95.0)) * 2.5)


def _filter_points(points: np.ndarray, point_filter: str) -> np.ndarray:
    if not point_filter:
        return points
    fields = points.dtype.names or ()
    context = {field: points[field] for field in fields if points.dtype[field].shape == ()}
    context["np"] = np
    try:
        mask = eval(point_filter, {"__builtins__": {}}, context)
    except Exception as exc:
        raise ValueError(f"invalid pointcloud_only.filter: {exc}") from exc
    mask = np.asarray(mask, dtype=bool)
    if mask.shape != (len(points),):
        raise ValueError("pointcloud_only.filter must return one boolean value per point")
    return points[mask]


def _scalar_fields(points: np.ndarray) -> list[str]:
    fields = []
    for field in points.dtype.names or ():
        dtype = points.dtype[field]
        if dtype.shape:
            continue
        if np.issubdtype(dtype, np.number):
            fields.append(field)
    return fields


def _numeric_field_values(points: np.ndarray, field: str) -> np.ndarray:
    if field not in (points.dtype.names or ()):
        return np.empty(0, dtype=np.float64)
    dtype = points.dtype[field]
    if dtype.shape or not np.issubdtype(dtype, np.number):
        return np.empty(0, dtype=np.float64)
    values = np.asarray(points[field], dtype=np.float64)
    if field == "timestamp":
        finite = values[np.isfinite(values)]
        if len(finite):
            values = values - float(np.min(finite))
    return values


def _finite_range(values: np.ndarray) -> tuple[float | None, float | None]:
    finite = values[np.isfinite(values)]
    if len(finite) == 0:
        return None, None
    minimum = float(np.min(finite))
    maximum = float(np.max(finite))
    if minimum == maximum:
        maximum = _next_distinct_float(minimum)
    return minimum, maximum


def _optional_config_float(value, default: float | None) -> float | None:
    if value is None or value == "":
        return default
    return float(value)


def _point_colors(points: np.ndarray, config: dict[str, object]):
    field = str(config.get("active_field", ""))
    mode = str(config.get("color_mode", "solid"))
    if not field or mode == "solid":
        return DEFAULT_POINT_COLOR

    values = _numeric_field_values(points, field)
    if len(values) != len(points):
        return DEFAULT_POINT_COLOR
    fallback_min, fallback_max = _finite_range(values)
    if fallback_min is None or fallback_max is None:
        return DEFAULT_POINT_COLOR
    color_min = _optional_config_float(config.get("color_min"), fallback_min)
    color_max = _optional_config_float(config.get("color_max"), fallback_max)
    if color_min is None or color_max is None or color_min >= color_max:
        return DEFAULT_POINT_COLOR

    normalized = _normalize_color_values(values, color_min, color_max)
    rgb = _color_mode_rgb(normalized, mode)
    alpha = np.ones((len(points), 1), dtype=np.float32)
    return np.concatenate([rgb, alpha], axis=1)


def _normalize_color_values(values: np.ndarray, color_min: float, color_max: float) -> np.ndarray:
    normalized = (values.astype(np.float64, copy=False) - color_min) / (color_max - color_min)
    normalized = np.clip(normalized, 0.0, 1.0)
    normalized[~np.isfinite(normalized)] = 0.0
    return normalized


def _color_mode_rgb(values: np.ndarray, mode: str) -> np.ndarray:
    values = values.astype(np.float32, copy=False)
    if mode == "gray":
        return np.column_stack([values, values, values]).astype(np.float32, copy=False)
    if mode == "jet":
        red = np.clip(1.5 - np.abs(4.0 * values - 3.0), 0.0, 1.0)
        green = np.clip(1.5 - np.abs(4.0 * values - 2.0), 0.0, 1.0)
        blue = np.clip(1.5 - np.abs(4.0 * values - 1.0), 0.0, 1.0)
        return np.column_stack([red, green, blue]).astype(np.float32, copy=False)
    if mode in COLOR_GRADIENTS:
        return _interpolate_gradient(values, COLOR_GRADIENTS[mode])
    return np.column_stack([values, values, values]).astype(np.float32, copy=False)


def _interpolate_gradient(values: np.ndarray, stops: tuple[tuple[float, float, float], ...]) -> np.ndarray:
    gradient = np.asarray(stops, dtype=np.float32)
    scaled = np.clip(values, 0.0, 1.0) * (len(gradient) - 1)
    lower = np.floor(scaled).astype(np.int32)
    upper = np.clip(lower + 1, 0, len(gradient) - 1)
    weight = (scaled - lower).reshape(-1, 1)
    return gradient[lower] * (1.0 - weight) + gradient[upper] * weight


class HistogramRangeWidget(QLabel):
    range_changed = pyqtSignal(object, object)

    def __init__(self) -> None:
        super().__init__()
        self.values = np.empty(0, dtype=np.float64)
        self.histogram = np.empty(0, dtype=np.int64)
        self.min_value: float | None = None
        self.max_value: float | None = None
        self.start_value: float | None = None
        self.end_value: float | None = None
        self.active_handle: str | None = None
        self.setFixedHeight(110)
        self.setMouseTracking(True)

    def set_values(self, values: np.ndarray, start: float | None, end: float | None) -> None:
        finite = values[np.isfinite(values)]
        self.values = finite
        if len(finite) == 0:
            self.histogram = np.empty(0, dtype=np.int64)
            self.min_value = None
            self.max_value = None
            self.start_value = None
            self.end_value = None
            self.update()
            return
        self.min_value = float(np.min(finite))
        self.max_value = float(np.max(finite))
        if self.min_value == self.max_value:
            self.max_value = _next_distinct_float(self.min_value)
        self.histogram = _histogram_counts(finite, self.min_value, self.max_value)
        self.start_value = self._clamp_value(start if start is not None else self.min_value)
        self.end_value = self._clamp_value(end if end is not None else self.max_value)
        if self.start_value > self.end_value:
            self.start_value, self.end_value = self.end_value, self.start_value
        self.update()

    def selected_range(self) -> tuple[float | None, float | None]:
        return self.start_value, self.end_value

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(24, 24, 24))
        if self.min_value is None or self.max_value is None or len(self.histogram) == 0:
            painter.setPen(QColor(180, 180, 180))
            painter.drawText(self.rect(), Qt.AlignCenter, "No scalar field")
            return

        margin = 12
        left = margin
        right = self.width() - margin
        bottom = self.height() - 24
        top = 12
        plot_width = max(1, right - left)
        plot_height = max(1, bottom - top)

        selected_left = self._x_from_value(self.start_value)
        selected_right = self._x_from_value(self.end_value)
        painter.fillRect(selected_left, top, max(1, selected_right - selected_left), plot_height, QColor(40, 80, 120))

        max_count = max(1, int(np.max(self.histogram)))
        bin_width = plot_width / len(self.histogram)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(180, 180, 180))
        for index, count in enumerate(self.histogram):
            bar_height = int(plot_height * count / max_count)
            x = int(left + index * bin_width)
            width = max(1, int(bin_width))
            painter.drawRect(x, bottom - bar_height, width, bar_height)

        painter.setPen(QPen(QColor(255, 230, 80), 2))
        painter.drawLine(selected_left, top, selected_left, bottom)
        painter.drawLine(selected_right, top, selected_right, bottom)
        painter.setPen(QColor(220, 220, 220))
        label_top = bottom + 4
        label_height = 18
        painter.drawText(QRect(left, label_top, 240, label_height), Qt.AlignLeft | Qt.AlignVCenter, _format_scalar_value(self.min_value))
        painter.drawText(QRect(right - 240, label_top, 240, label_height), Qt.AlignRight | Qt.AlignVCenter, _format_scalar_value(self.max_value))

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or self.min_value is None:
            return
        x = event.x()
        start_x = self._x_from_value(self.start_value)
        end_x = self._x_from_value(self.end_value)
        self.active_handle = "start" if abs(x - start_x) <= abs(x - end_x) else "end"
        self._move_active_handle(x)

    def mouseMoveEvent(self, event) -> None:
        if self.active_handle:
            self._move_active_handle(event.x())

    def mouseReleaseEvent(self, event) -> None:
        self.active_handle = None

    def _move_active_handle(self, x: int) -> None:
        value = self._value_from_x(x)
        if value is None:
            return
        if self.active_handle == "start":
            self.start_value = min(value, self.end_value if self.end_value is not None else value)
        elif self.active_handle == "end":
            self.end_value = max(value, self.start_value if self.start_value is not None else value)
        self.range_changed.emit(self.start_value, self.end_value)
        self.update()

    def _x_from_value(self, value: float | None) -> int:
        if value is None or self.min_value is None or self.max_value is None:
            return 0
        margin = 12
        ratio = (value - self.min_value) / (self.max_value - self.min_value)
        return int(margin + np.clip(ratio, 0.0, 1.0) * max(1, self.width() - margin * 2))

    def _value_from_x(self, x: int) -> float | None:
        if self.min_value is None or self.max_value is None:
            return None
        margin = 12
        ratio = (x - margin) / max(1, self.width() - margin * 2)
        ratio = float(np.clip(ratio, 0.0, 1.0))
        return self.min_value + ratio * (self.max_value - self.min_value)

    def _clamp_value(self, value: float) -> float:
        if self.min_value is None or self.max_value is None:
            return value
        return float(np.clip(value, self.min_value, self.max_value))


def _histogram_counts(values: np.ndarray, minimum: float, maximum: float) -> np.ndarray:
    span = maximum - minimum
    if not np.isfinite(span) or span <= 0.0:
        return np.array([len(values)], dtype=np.int64)
    shifted = values - minimum
    try:
        return np.histogram(shifted, bins=64, range=(0.0, span))[0]
    except ValueError:
        return np.histogram(_normalize_color_values(values, minimum, maximum), bins=64, range=(0.0, 1.0))[0]


def _next_distinct_float(value: float) -> float:
    return float(np.nextafter(value, np.inf))


class ColorLegendWidget(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.field = ""
        self.mode = "solid"
        self.minimum = 0.0
        self.maximum = 1.0
        self.setFixedSize(124, 190)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_mapping(self, field: str, mode: str, minimum: float, maximum: float) -> None:
        self.field = field
        self.mode = mode
        self.minimum = minimum
        self.maximum = maximum
        self._resize_to_content()
        self.update()

    def _resize_to_content(self) -> None:
        ticks = (self.maximum, (self.minimum + self.maximum) / 2.0, self.minimum)
        metrics = self.fontMetrics()
        tick_width = max(metrics.horizontalAdvance(_format_scalar_value(value)) for value in ticks)
        field_width = metrics.horizontalAdvance(self.field)
        width = max(124, field_width + 20, tick_width + 74)
        self.setFixedWidth(width)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 170))
        painter.setPen(QColor(235, 235, 235))

        bar_width = 22
        bar_left = self.width() - bar_width - 18
        bar_top = 34
        bar_height = 122
        text_rect = QRect(10, 4, bar_left - 18, 20)
        painter.drawText(text_rect, Qt.AlignRight | Qt.AlignVCenter, self.field)
        samples = np.linspace(1.0, 0.0, bar_height, dtype=np.float32)
        colors = _color_mode_rgb(samples, self.mode)
        for row, rgb in enumerate(colors):
            color = QColor.fromRgbF(float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
            painter.fillRect(bar_left, bar_top + row, bar_width, 1, color)
        painter.setPen(QColor(230, 230, 230))
        painter.drawRect(bar_left, bar_top, bar_width, bar_height)

        ticks = (self.maximum, (self.minimum + self.maximum) / 2.0, self.minimum)
        tick_positions = (bar_top, bar_top + bar_height // 2, bar_top + bar_height)
        for value, y in zip(ticks, tick_positions):
            painter.drawLine(bar_left - 10, y, bar_left - 4, y)
            painter.drawText(QRect(10, y - 9, bar_left - 18, 18), Qt.AlignRight | Qt.AlignVCenter, _format_scalar_value(value))


def _close_shortcuts(parent, close_callback) -> list[QShortcut]:
    shortcuts = []
    shortcut = QShortcut(QKeySequence.Close, parent)
    shortcut.setContext(Qt.WindowShortcut)
    shortcut.activated.connect(close_callback)
    shortcuts.append(shortcut)
    return shortcuts


class _CloseKeyFilter(QObject):
    def __init__(self, close_callback, parent=None) -> None:
        super().__init__(parent)
        self.close_callback = close_callback

    def eventFilter(self, _watched, event) -> bool:
        if _is_close_key_event(event):
            self.close_callback()
            event.accept()
            return True
        return False


def _is_close_key_event(event) -> bool:
    if event.type() != QEvent.KeyPress:
        return False
    return event.matches(QKeySequence.Close)


def _load_gl():
    global _GL
    if _GL is None:
        try:
            import pyqtgraph.opengl as gl
        except ModuleNotFoundError as exc:
            raise RuntimeError("lidar-viewer requires pyqtgraph and PyOpenGL") from exc
        _GL = gl
    return _GL


def _axis_items(gl) -> list:
    axis_length = 0.5
    axis_width = 3
    axes = (
        ([[0, 0, 0], [axis_length, 0, 0]], (1.0, 0.0, 0.0, 1.0)),
        ([[0, 0, 0], [0, axis_length, 0]], (0.0, 1.0, 0.0, 1.0)),
        ([[0, 0, 0], [0, 0, axis_length]], (0.0, 0.0, 1.0, 1.0)),
    )
    return [
        gl.GLLinePlotItem(pos=np.array(points, dtype=np.float32), color=color, width=axis_width, antialias=True, mode="lines")
        for points, color in axes
    ]


def _matrix_to_numpy(matrix) -> np.ndarray:
    return np.array(matrix.copyDataTo(), dtype=np.float32).reshape(4, 4)


def _format_scalar_value(value: float) -> str:
    if not np.isfinite(value):
        return str(value)
    rounded = round(value)
    if abs(value - rounded) < 1e-6:
        return str(int(rounded))
    if abs(value) >= 1_000_000:
        return f"{value:.3f}".rstrip("0").rstrip(".")
    if abs(value) >= 1.0:
        return f"{value:.4f}".rstrip("0").rstrip(".")
    if abs(value) >= 0.001:
        return f"{value:.6f}".rstrip("0").rstrip(".")
    return f"{value:.9f}".rstrip("0").rstrip(".")

def _format_table_value(value, field_name: str) -> str:
    if isinstance(value, float) or isinstance(value, np.floating):
        if field_name == "timestamp":
            return str(value)
        if int(value) == value:
            return str(int(value))
        return f"{value:.2f}"
    return str(value)
