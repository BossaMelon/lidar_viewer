import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from lidar_viewer import viewer as viewer_module

from lidar_viewer.viewer import (
    LiveViewer,
    RollingFrameRate,
    ViewerOptions,
    _activate_live_viewer,
    _empty_point_cloud,
    _format_live_status,
    _live_camera_distance,
    _numeric_field_values,
    _point_colors,
)


class RollingFrameRateTest(unittest.TestCase):
    def test_dump_filename_has_no_hesai_prefix(self):
        path = viewer_module._next_dump_path(
            Path("/tmp/pcd_dumps"),
            datetime(2026, 7, 11, 14, 30, 52, 381000),
        )

        self.assertEqual(path.name, "20260711_143052_381.pcd")

    def test_all_viewer_shortcuts_use_the_same_window_shortcut_registration_as_c(self):
        class Signal:
            def connect(self, callback):
                self.callback = callback

        class Shortcut:
            created = []

            def __init__(self, sequence, _parent):
                self.sequence = sequence
                self.activated = Signal()
                self.context = None
                self.created.append(self)

            def setContext(self, context):
                self.context = context

        class Widget:
            def installEventFilter(self, _filter):
                pass

        class Viewer:
            shortcuts = []
            gl_view = Widget()

            def installEventFilter(self, _filter):
                pass

            def close(self):
                pass

            def _show_config(self):
                pass

            def _adjust_point_size(self, _delta):
                pass

            def _reset_view(self):
                pass

            def _toggle_info(self):
                pass

            def _toggle_playback(self):
                pass

            def _dump_current_frame(self):
                pass

        viewer = Viewer()
        with (
            patch("lidar_viewer.viewer._close_shortcuts", return_value=[]),
            patch("lidar_viewer.viewer._CloseKeyFilter", return_value=object()),
            patch("lidar_viewer.viewer.QShortcut", Shortcut),
            patch("lidar_viewer.viewer.QKeySequence", side_effect=lambda key: key),
        ):
            LiveViewer._init_shortcuts(viewer)

        self.assertEqual([shortcut.sequence for shortcut in Shortcut.created], ["c", "+", "=", "-", "r", "i", "Space", "d"])
        self.assertTrue(all(shortcut.context == viewer_module.Qt.WindowShortcut for shortcut in Shortcut.created))

    def test_dump_root_uses_startup_working_directory(self):
        launch_directory = Path("/tmp/hesai-launch")
        with patch("lidar_viewer.viewer.Path.cwd", return_value=launch_directory):
            self.assertEqual(viewer_module._default_dump_root(), launch_directory / "pcd_dumps")

    def test_dump_snapshots_unfiltered_current_frame_and_rejects_busy_request(self):
        dtype = np.dtype(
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
        )

        class Future:
            def add_done_callback(self, callback):
                self.callback = callback

        class Executor:
            def submit(self, *args):
                self.submitted = args
                return Future()

        class Viewer:
            def __init__(self):
                self.current_point_cloud = SimpleNamespace(points=np.zeros(3, dtype=dtype))
                self.visible_points = self.current_point_cloud.points[:1]
                self.dump_in_progress = False
                self.dump_root = Path("/tmp/output/pcd_dumps")
                self.dump_executor = Executor()
                self.statuses = []

            def _set_dump_status(self, status):
                self.statuses.append(status)

            def _emit_dump_result(self, _path, _future):
                pass

        viewer = Viewer()
        LiveViewer._dump_current_frame(viewer)

        writer, path, snapshot = viewer.dump_executor.submitted
        self.assertIs(writer, viewer_module.write_binary_pcd)
        self.assertEqual(path.parent, viewer.dump_root)
        self.assertEqual(len(snapshot), 3)
        self.assertIsNot(snapshot, viewer.current_point_cloud.points)
        viewer.current_point_cloud.points["x"] = 99.0
        self.assertTrue(np.all(snapshot["x"] == 0.0))

        LiveViewer._dump_current_frame(viewer)
        self.assertEqual(viewer.statuses[-1], "Dump busy")

    def test_dump_status_is_preserved_in_info_text(self):
        class Label:
            def __init__(self):
                self.text = ""

            def setText(self, text):
                self.text = text

            def show(self):
                pass

            def hide(self):
                pass

        class Viewer:
            fps_label = Label()
            frame_source = object()
            dump_status = "Saved hesai_test.pcd"
            info_visible = True

            def _position_fps_label(self):
                pass

        viewer = Viewer()
        LiveViewer._set_fps_text(viewer, 20.0)
        self.assertIn("FPS: 20.0", viewer.fps_label.text)
        self.assertIn("Saved hesai_test.pcd", viewer.fps_label.text)

    def test_space_toggles_live_playback(self):
        class Timer:
            def __init__(self, active):
                self.active = active
                self.started_with = None

            def isActive(self):
                return self.active

            def stop(self):
                self.active = False

            def start(self, interval):
                self.active = True
                self.started_with = interval

        class Viewer:
            options = ViewerOptions(fps=20)

        viewer = Viewer()
        viewer.timer = Timer(True)
        LiveViewer._toggle_playback(viewer)
        self.assertFalse(viewer.timer.isActive())

        LiveViewer._toggle_playback(viewer)
        self.assertTrue(viewer.timer.isActive())
        self.assertEqual(viewer.timer.started_with, 50)

    def test_paused_selection_passes_all_fields_to_inspector(self):
        dtype = np.dtype(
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
        )

        class Timer:
            def isActive(self):
                return False

        class Viewer:
            timer = Timer()
            visible_xyz = np.ones((2, 3), dtype=np.float32)
            visible_points = np.zeros(2, dtype=dtype)

            def _screen_selection_mask(self, _rect):
                return np.array([True, False])

            def pointcloud_inspect_window(self, title, points):
                self.inspected = (title, points)

        viewer = Viewer()
        LiveViewer.handle_select(viewer, object())

        self.assertEqual(viewer.inspected[0], "Point Inspect")
        self.assertEqual(viewer.inspected[1].dtype.names, dtype.names)
        self.assertEqual(len(viewer.inspected[1]), 1)

    def test_point_size_shortcut_uses_half_point_steps(self):
        class Viewer:
            pointcloud_config = {"size": 2.0}
            options = ViewerOptions(point_size=2.0)

            def __init__(self):
                self.applied_configs = []

            def _apply_config(self, config):
                self.applied_configs.append(config)

        viewer = Viewer()

        LiveViewer._adjust_point_size(viewer, 0.5)
        LiveViewer._adjust_point_size(viewer, -0.5)

        self.assertEqual(viewer.applied_configs[0]["pointcloud_only"]["size"], 2.5)
        self.assertEqual(viewer.applied_configs[1]["pointcloud_only"]["size"], 1.5)

    def test_point_size_shortcut_clamps_at_half_point(self):
        class Viewer:
            pointcloud_config = {"size": 0.5}
            options = ViewerOptions(point_size=0.5)

            def __init__(self):
                self.applied_config = None

            def _apply_config(self, config):
                self.applied_config = config

        viewer = Viewer()

        LiveViewer._adjust_point_size(viewer, -0.5)

        self.assertEqual(viewer.applied_config["pointcloud_only"]["size"], 0.5)

    def test_reset_view_restores_default_camera(self):
        class Camera:
            def __init__(self):
                self.positions = []

            def setCameraPosition(self, **position):
                self.positions.append(position)

        class Viewer:
            gl_view = Camera()

        viewer = Viewer()

        LiveViewer._reset_view(viewer)

        self.assertEqual(viewer.gl_view.positions, [{"distance": 10, "elevation": 70, "azimuth": -90}])

    def test_info_toggle_hides_and_restores_overlays(self):
        class Widget:
            def __init__(self):
                self.visible = True

            def show(self):
                self.visible = True

            def hide(self):
                self.visible = False

        class Viewer:
            def __init__(self):
                self.info_visible = True
                self.fps_label = Widget()
                self.color_legend = Widget()
                self.render_count = 0

            def _render_current_frame(self):
                self.render_count += 1

        viewer = Viewer()

        LiveViewer._toggle_info(viewer)
        self.assertFalse(viewer.info_visible)
        self.assertFalse(viewer.fps_label.visible)
        self.assertFalse(viewer.color_legend.visible)

        LiveViewer._toggle_info(viewer)
        self.assertTrue(viewer.info_visible)
        self.assertTrue(viewer.fps_label.visible)
        self.assertEqual(viewer.render_count, 1)

    def test_hidden_info_stays_hidden_during_refresh(self):
        class Label:
            def __init__(self):
                self.visible = False

            def setText(self, _text):
                pass

            def show(self):
                self.visible = True

            def hide(self):
                self.visible = False

        class Legend(Label):
            def set_mapping(self, *_args):
                pass

        class Viewer:
            info_visible = False
            frame_source = object()
            pointcloud_config = {
                "active_field": "intensity",
                "color_mode": "hot",
                "color_min": 0.0,
                "color_max": 2.0,
            }
            fps_label = Label()
            color_legend = Legend()

            def _position_fps_label(self):
                pass

            def _position_color_legend(self):
                pass

        viewer = Viewer()
        points = np.array([(0.0,), (1.0,), (2.0,)], dtype=[("intensity", np.float32)])

        LiveViewer._set_fps_text(viewer, 10.0)
        LiveViewer._update_color_legend(viewer, points)

        self.assertFalse(viewer.fps_label.visible)
        self.assertFalse(viewer.color_legend.visible)

    def test_reports_average_rate_over_recent_frame_times(self):
        meter = RollingFrameRate(window_seconds=1.0)

        self.assertIsNone(meter.update(10.0))
        self.assertAlmostEqual(meter.update(10.08), 12.5)
        self.assertAlmostEqual(meter.update(10.20), 10.0)
        self.assertAlmostEqual(meter.update(10.30), 10.0)

    def test_status_text_names_native_counters_without_calling_them_packet_loss(self):
        text = _format_live_status(
            10.0,
            {
                "latest_frame_points": 123456,
                "received_packets": 10000,
                "parse_errors": 2,
                "replaced_display_frames": 3,
                "sequence_gaps": 4,
                "dropped_incomplete_frames": 5,
            },
        )

        self.assertEqual(
            text,
            "FPS: 10.0 | Points: 123,456 | Packets: 10,000\n"
            "Seq gaps: 4 | Dropped scans: 5 | Parse errors: 2 | UI replaced: 3",
        )

    def test_runtime_failure_is_displayed_and_exits_nonzero(self):
        class Source:
            def stats(self):
                return {"runtime_error": "bind failed"}

            def latest_frame(self):
                raise AssertionError("runtime failure must be handled before polling frames")

        class Timer:
            stopped = False

            def stop(self):
                self.stopped = True

        class App:
            exit_code = None

            def exit(self, code):
                self.exit_code = code

        class Viewer:
            frame_source = Source()
            timer = Timer()
            actual_fps = None
            runtime_error = None
            rendered_error = None

            def _set_fps_text(self, _fps):
                self.rendered_error = self.frame_source.stats()["runtime_error"]

        viewer = Viewer()
        app = App()
        with patch("lidar_viewer.viewer.QApplication.instance", return_value=app):
            LiveViewer._poll_live_frame(viewer)

        self.assertEqual(viewer.runtime_error, "bind failed")
        self.assertEqual(viewer.rendered_error, "bind failed")
        self.assertTrue(viewer.timer.stopped)
        self.assertEqual(app.exit_code, 1)

    def test_live_viewer_is_shown_before_receiver_starts(self):
        events = []

        class Viewer:
            def show(self):
                events.append("show")

        class Source:
            def start(self):
                events.append("start")

        _activate_live_viewer(Viewer(), Source())

        self.assertEqual(events, ["show", "start"])

    def test_live_camera_distance_uses_point_cloud_scale(self):
        xyz = np.array([[0.0, 0.0, 0.0], [3.0, 0.0, 0.0], [0.0, 4.0, 0.0]], dtype=np.float32)

        distance = _live_camera_distance(xyz)

        self.assertGreaterEqual(distance, 5.0)
        self.assertLess(distance, 15.0)

    def test_live_camera_distance_is_not_dominated_by_sparse_far_returns(self):
        xyz = np.zeros((1001, 3), dtype=np.float32)
        xyz[:1000, 0] = 4.0
        xyz[-1, 0] = 100.0

        self.assertLess(_live_camera_distance(xyz), 20.0)

    def test_live_camera_is_fitted_once_and_not_reset_by_later_frames(self):
        near_frame = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
        far_frame = np.array([[10.0, 0.0, 0.0]], dtype=np.float32)

        class Source:
            def __init__(self):
                self.frames = [near_frame, far_frame]

            def latest_frame(self):
                return self.frames.pop(0)

        class Camera:
            def __init__(self):
                self.positions = []

            def setCameraPosition(self, **position):
                self.positions.append(position)

        class Viewer:
            def __init__(self):
                self.frame_source = Source()
                self.gl_view = Camera()
                self.current_point_cloud = None
                self.visible_xyz = np.empty((0, 3), dtype=np.float32)
                self.live_camera_fitted = False
                self.live_camera_distance = 0.0

            def _render_current_frame(self):
                self.visible_xyz = self.current_point_cloud

            def _update_actual_fps(self):
                pass

        viewer = Viewer()
        LiveViewer._poll_live_frame(viewer)
        LiveViewer._poll_live_frame(viewer)

        self.assertEqual(viewer.gl_view.positions, [{"distance": 5.0}])
        np.testing.assert_array_equal(viewer.visible_xyz, far_frame)

    def test_initial_live_frame_exposes_complete_point_fields(self):
        self.assertEqual(
            _empty_point_cloud().points.dtype.names,
            ("x", "y", "z", "intensity", "timestamp", "ring", "distance", "azimuth", "elevation"),
        )

    def test_timestamp_visualization_uses_frame_relative_seconds(self):
        dtype = np.dtype([("timestamp", np.float64)])
        first = np.array([(1_783_700_136.841,), (1_783_700_136.891,), (1_783_700_136.942,)], dtype=dtype)
        second = np.array([(1_783_700_146.841,), (1_783_700_146.891,), (1_783_700_146.942,)], dtype=dtype)

        first_values = _numeric_field_values(first, "timestamp")
        second_values = _numeric_field_values(second, "timestamp")

        np.testing.assert_allclose(first_values, [0.0, 0.05, 0.101], atol=2e-7)
        np.testing.assert_allclose(second_values, first_values, atol=2e-7)

        config = {
            "active_field": "timestamp",
            "color_mode": "hot",
            "color_min": 0.0,
            "color_max": 0.101,
        }
        first_colors = _point_colors(first, config)
        second_colors = _point_colors(second, config)
        np.testing.assert_allclose(second_colors, first_colors, atol=1e-6)
        self.assertGreater(len(np.unique(first_colors, axis=0)), 1)


if __name__ == "__main__":
    unittest.main()
