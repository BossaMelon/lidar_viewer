import unittest

import numpy as np

from hesai_viewer.viewer import (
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

        self.assertEqual(viewer.gl_view.positions, [{"distance": 100, "elevation": 70, "azimuth": -90}])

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

    def test_initial_live_frame_only_exposes_xyzit_fields(self):
        self.assertEqual(
            _empty_point_cloud().points.dtype.names,
            ("x", "y", "z", "intensity", "timestamp"),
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
