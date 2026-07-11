import unittest
from pathlib import Path
import subprocess
import sys

from tools.benchmark_native import build_parser


class BenchmarkCliTest(unittest.TestCase):
    def test_defaults_match_current_p128_setup(self):
        args = build_parser().parse_args([])

        self.assertEqual(args.port, 7505)
        self.assertEqual(args.seconds, 10.0)
        self.assertFalse(hasattr(args, "bind_ip"))
        self.assertFalse(hasattr(args, "lidar_ip"))

    def test_script_can_be_executed_directly_from_project_root(self):
        root = Path(__file__).resolve().parents[1]

        result = subprocess.run(
            [sys.executable, str(root / "tools" / "benchmark_native.py"), "--help"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Measure the native P128 live receive pipeline", result.stdout)


if __name__ == "__main__":
    unittest.main()
