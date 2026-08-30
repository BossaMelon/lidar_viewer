import contextlib
import io
import unittest
from unittest.mock import patch

from lidar_viewer.cli import build_parser, create_live_source, main, parse_cli_args
from lidar_viewer.native_udp import P128NativeSource


class CliDefaultsTest(unittest.TestCase):
    def test_defaults_match_current_lidar_setup(self):
        parser = build_parser()

        args = parser.parse_args([])

        self.assertEqual(args.port, 7505)
        self.assertEqual(args.lidar, "p128")
        self.assertIsNone(args.max_points)
        self.assertIsNone(args.duration)
        self.assertFalse(args.network_check)
        self.assertFalse(hasattr(args, "bind_ip"))
        self.assertFalse(hasattr(args, "lidar_ip"))

    def test_cli_uses_native_source(self):
        args = build_parser().parse_args([])

        source = create_live_source(args)

        self.assertIsInstance(source, P128NativeSource)
        self.assertFalse(hasattr(source, "bind_ip"))
        self.assertFalse(hasattr(source, "lidar_ip"))

    def test_cli_has_no_modes(self):
        args = parse_cli_args([])

        self.assertEqual(args.port, 7505)
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                parse_cli_args(["live"])
            with self.assertRaises(SystemExit):
                parse_cli_args(["unknown-mode"])

    def test_et30x_requires_laser_acknowledgement_and_correction(self):
        args = build_parser().parse_args(["--lidar", "et30x"])
        with self.assertRaisesRegex(ValueError, "acknowledge-laser"):
            create_live_source(args)

        args = build_parser().parse_args(["--lidar", "et30x", "--acknowledge-laser"])
        with self.assertRaisesRegex(ValueError, "correction"):
            create_live_source(args)

    def test_duration_is_parsed_for_bounded_live_validation(self):
        args = parse_cli_args(["--duration", "15"])

        self.assertEqual(args.duration, 15.0)

    def test_et30x_network_check_does_not_require_runtime_inputs(self):
        args = parse_cli_args(["--lidar", "et30x", "--network-check"])

        self.assertTrue(args.network_check)
        self.assertIsNone(args.correction)
        self.assertFalse(args.acknowledge_laser)

    def test_runtime_failure_returns_nonzero_and_is_printed(self):
        with (
            patch("lidar_viewer.cli.create_live_source", return_value=object()),
            patch(
                "lidar_viewer.viewer.run_live_lidar_viewer",
                side_effect=RuntimeError("ET30X runtime failed: bind failed"),
            ),
            contextlib.redirect_stderr(io.StringIO()) as stderr,
        ):
            result = main([])

        self.assertEqual(result, 1)
        self.assertIn("ET30X runtime failed: bind failed", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
