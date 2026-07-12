from __future__ import annotations

import argparse
import sys
from typing import List, Optional


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="View live Hesai P128 UDP point clouds.")
    parser.add_argument("--port", type=int, default=7505, help="local UDP port for point cloud packets")
    parser.add_argument("--fps", type=int, default=20, help="viewer refresh FPS")
    parser.add_argument("--point-size", type=float, default=2.0, help="rendered point size in pixels")
    parser.add_argument("--max-points", type=int, help="maximum rendered points per frame")
    return parser


def create_live_source(args):
    from lidar_viewer.native_udp import P128NativeSource

    return P128NativeSource(port=args.port)


def parse_cli_args(argv: Optional[List[str]] = None):
    return build_parser().parse_args(sys.argv[1:] if argv is None else argv)


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parse_cli_args(argv)

    try:
        from lidar_viewer.viewer import ViewerOptions, run_live_lidar_viewer
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    options = ViewerOptions(
        fps=args.fps,
        point_size=args.point_size,
        max_points=args.max_points,
    )

    try:
        return run_live_lidar_viewer(create_live_source(args), options)
    except KeyboardInterrupt:
        return 130
    except ValueError as exc:
        parser.error(str(exc))
        return 2
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
