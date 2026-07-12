import tempfile
import unittest
from pathlib import Path

import numpy as np


POINT_DTYPE = np.dtype(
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


class BinaryPcdWriterTest(unittest.TestCase):
    def test_writes_packed_binary_pcd_with_all_point_fields(self):
        from lidar_viewer.pcd_writer import write_binary_pcd

        points = np.zeros(2, dtype=POINT_DTYPE)
        points[0] = (1.0, 2.0, 3.0, 42, 123.5, 7, 4.0, 13.25, 14.5)
        points[1] = (-1.0, -2.0, -3.0, 99, 124.5, 127, 8.0, 270.0, -25.0)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "frame.pcd"
            write_binary_pcd(path, points)
            content = path.read_bytes()

        header, payload = content.split(b"DATA binary\n", 1)
        self.assertIn(b"FIELDS x y z intensity timestamp ring distance azimuth elevation\n", header)
        self.assertIn(b"SIZE 4 4 4 1 8 2 4 4 4\n", header)
        self.assertIn(b"TYPE F F F U F U F F F\n", header)
        self.assertIn(b"COUNT 1 1 1 1 1 1 1 1 1\n", header)
        self.assertIn(b"WIDTH 2\n", header)
        self.assertIn(b"POINTS 2\n", header)
        decoded = np.frombuffer(payload, dtype=POINT_DTYPE)
        np.testing.assert_array_equal(decoded, points)


if __name__ == "__main__":
    unittest.main()
