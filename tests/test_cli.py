import contextlib
import io
import unittest

from hesai_viewer.cli import build_parser, create_live_source, parse_cli_args
from hesai_viewer.native_udp import P128NativeSource


class CliDefaultsTest(unittest.TestCase):
    def test_defaults_match_current_lidar_setup(self):
        parser = build_parser()

        args = parser.parse_args([])

        self.assertEqual(args.port, 7505)
        self.assertIsNone(args.max_points)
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


if __name__ == "__main__":
    unittest.main()
