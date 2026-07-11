from __future__ import annotations

from pathlib import Path

import numpy as np


POINT_FIELDS = ("x", "y", "z", "intensity", "timestamp", "ring", "distance", "azimuth", "elevation")
PACKED_POINT_DTYPE = np.dtype(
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


def write_binary_pcd(path: Path, points: np.ndarray) -> None:
    missing = [field for field in POINT_FIELDS if field not in (points.dtype.names or ())]
    if missing:
        raise ValueError(f"point cloud is missing fields: {', '.join(missing)}")

    packed = np.empty(len(points), dtype=PACKED_POINT_DTYPE)
    for field in POINT_FIELDS:
        packed[field] = points[field]

    header = (
        "# .PCD v0.7 - Point Cloud Data file format\n"
        "VERSION 0.7\n"
        "FIELDS x y z intensity timestamp ring distance azimuth elevation\n"
        "SIZE 4 4 4 1 8 2 4 4 4\n"
        "TYPE F F F U F U F F F\n"
        "COUNT 1 1 1 1 1 1 1 1 1\n"
        f"WIDTH {len(points)}\n"
        "HEIGHT 1\n"
        "VIEWPOINT 0 0 0 1 0 0 0\n"
        f"POINTS {len(points)}\n"
        "DATA binary\n"
    ).encode("ascii")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as output:
        output.write(header)
        output.write(packed.tobytes())
