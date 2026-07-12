from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hesai_viewer import _p128_native


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Measure the native P128 live receive pipeline.")
    parser.add_argument("--port", type=int, default=7505)
    parser.add_argument("--seconds", type=float, default=10.0)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.seconds <= 0:
        raise SystemExit("--seconds must be greater than zero")

    receiver = _p128_native.Receiver(args.port)
    frame_points: list[int] = []
    frame_times: list[float] = []
    receiver.start()
    start = time.monotonic()
    try:
        deadline = start + args.seconds
        while time.monotonic() < deadline:
            frame = receiver.latest_frame()
            if frame is not None:
                frame_points.append(len(frame))
                frame_times.append(time.monotonic())
            time.sleep(0.005)
    finally:
        receiver.stop()

    elapsed = time.monotonic() - start
    stats = receiver.stats()
    print(f"elapsed_s: {elapsed:.3f}")
    print(f"received_packets: {stats['received_packets']}")
    print(f"parsed_packets: {stats['parsed_packets']}")
    print(f"packet_rate_hz: {stats['received_packets'] / elapsed:.2f}")
    print(f"parse_errors: {stats['parse_errors']}")
    print(f"completed_frames: {stats['completed_frames']}")
    print(f"completed_frame_rate_hz: {stats['completed_frames'] / elapsed:.2f}")
    print(f"delivered_frames: {len(frame_points)}")
    print(f"replaced_display_frames: {stats['replaced_display_frames']}")
    print(f"sequence_gaps: {stats['sequence_gaps']}")
    print(f"duplicate_packets: {stats['duplicate_packets']}")
    print(f"out_of_order_packets: {stats['out_of_order_packets']}")
    print(f"dropped_incomplete_frames: {stats['dropped_incomplete_frames']}")
    print(f"latest_frame_blocks: {stats['latest_frame_blocks']}")
    print(f"receive_buffer_bytes: {stats['receive_buffer_bytes']}")
    if frame_points:
        print(
            "frame_points_min_mean_max: "
            f"{min(frame_points)} {statistics.mean(frame_points):.1f} {max(frame_points)}"
        )
    if len(frame_times) > 1:
        intervals = np.diff(frame_times) * 1000.0
        print(
            "frame_interval_ms_p50_p95_max: "
            f"{np.percentile(intervals, 50):.2f} "
            f"{np.percentile(intervals, 95):.2f} "
            f"{np.max(intervals):.2f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
