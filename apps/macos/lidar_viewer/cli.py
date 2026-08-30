from __future__ import annotations

import argparse
import sys
from typing import List, Optional


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="View live lidar point clouds.")
    parser.add_argument("--lidar", choices=("p128", "et30x"), default="p128", help="lidar data source")
    parser.add_argument("--port", type=int, default=7505, help="local UDP port for point cloud packets")
    parser.add_argument("--fps", type=int, default=20, help="viewer refresh FPS")
    parser.add_argument("--point-size", type=float, default=2.0, help="rendered point size in pixels")
    parser.add_argument("--max-points", type=int, help="maximum rendered points per frame")
    parser.add_argument("--duration", type=float, help="automatically close after this many seconds")
    parser.add_argument("--correction", help="ET30X binary ACL/correction file")
    parser.add_argument("--acknowledge-laser", action="store_true", help="required for ET30X active mode")
    parser.add_argument("--nm-host-ip", default="10.127.2.101")
    parser.add_argument("--control-host-ip", default="10.23.2.101")
    parser.add_argument("--pointcloud-host-ip", default="10.24.2.101")
    parser.add_argument(
        "--network-check",
        action="store_true",
        help="validate ET30X VLAN interfaces and exit without activating the lidar",
    )
    return parser


def create_live_source(args):
    if args.lidar == "et30x":
        if not args.acknowledge_laser:
            raise ValueError("ET30X viewing requires --acknowledge-laser")
        if not args.correction:
            raise ValueError("ET30X viewing requires --correction")
        from pathlib import Path
        from lidar_viewer.et30x_udp import ET30XFrameSource

        return ET30XFrameSource(
            correction_path=Path(args.correction),
            nm_host_ip=args.nm_host_ip,
            control_host_ip=args.control_host_ip,
            pointcloud_host_ip=args.pointcloud_host_ip,
        )
    from lidar_viewer.native_udp import P128NativeSource

    return P128NativeSource(port=args.port)


def parse_cli_args(argv: Optional[List[str]] = None):
    return build_parser().parse_args(sys.argv[1:] if argv is None else argv)


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parse_cli_args(argv)

    if args.network_check and args.lidar != "et30x":
        parser.error("--network-check requires --lidar et30x")
    if args.lidar == "et30x":
        from lidar_viewer.et30x_network import check_et30x_network

        try:
            network_state = check_et30x_network(
                nm_host_ip=args.nm_host_ip,
                control_host_ip=args.control_host_ip,
                pointcloud_host_ip=args.pointcloud_host_ip,
            )
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        if args.network_check:
            print(network_state.summary())
            return 0

    try:
        from lidar_viewer.viewer import ViewerOptions, run_live_lidar_viewer
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    options = ViewerOptions(
        fps=args.fps,
        point_size=args.point_size,
        max_points=args.max_points,
        duration_seconds=args.duration,
    )

    try:
        source = create_live_source(args)
        result = run_live_lidar_viewer(source, options)
        if args.duration is not None:
            stats = source.stats()
            print(
                "Live summary: "
                f"packets={int(stats.get('received_packets', 0))} "
                f"frames={int(stats.get('completed_frames', 0))} "
                f"points={int(stats.get('latest_frame_points', 0))}"
            )
        return result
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
