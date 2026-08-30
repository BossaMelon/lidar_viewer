from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import threading
from types import SimpleNamespace
from typing import Any

import numpy as np

from lidar_viewer.point_cloud import PointCloud


ET30X_POINT_DTYPE = np.dtype(
    [("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("intensity", "<f4")]
)


def _load_adapter() -> SimpleNamespace:
    try:
        from et30x_adapter.config import DEFAULT_CONFIG
        from et30x_adapter.decoder import ET30XCorrection
        from et30x_adapter.runtime import ET30XRuntime
        from et30x_adapter.viewer import LivePointCloudStream
    except ImportError as exc:
        raise RuntimeError(
            "ET30X support requires the et30x-adapter package in this Python environment"
        ) from exc
    return SimpleNamespace(
        DEFAULT_CONFIG=DEFAULT_CONFIG,
        ET30XCorrection=ET30XCorrection,
        ET30XRuntime=ET30XRuntime,
        LivePointCloudStream=LivePointCloudStream,
    )


class ET30XFrameSource:
    """Adapt the ET30X control/decoder pipeline to the native Mac viewer API."""

    def __init__(
        self,
        *,
        correction_path: Path,
        nm_host_ip: str = "10.127.2.101",
        control_host_ip: str = "10.23.2.101",
        pointcloud_host_ip: str = "10.24.2.101",
        adapter: SimpleNamespace | None = None,
    ) -> None:
        self._adapter = adapter or _load_adapter()
        base = self._adapter.DEFAULT_CONFIG
        self._config = replace(
            base,
            nm=replace(base.nm, host_ip=nm_host_ip),
            control=replace(base.control, host_ip=control_host_ip),
            pointcloud=replace(base.pointcloud, host_ip=pointcloud_host_ip),
        )
        self._correction = self._adapter.ET30XCorrection.load(Path(correction_path))
        self._stream = None
        self._runtime = None
        self._thread: threading.Thread | None = None
        self._generation = 0
        self._runtime_error: str | None = None
        self._last_stats: dict[str, Any] = {}

    def start(self) -> None:
        if self._thread is not None:
            return
        self._runtime_error = None
        self._last_stats = {}
        self._stream = self._adapter.LivePointCloudStream(self._correction)
        self._runtime = self._adapter.ET30XRuntime(
            self._config,
            duration=365.0 * 24.0 * 60.0 * 60.0,
            capture_dir=None,
            send_control=True,
            mode="active",
            pointcloud_callback=self._stream.submit_datagram,
        )
        self._thread = threading.Thread(target=self._run, name="et30x-runtime", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        runtime, thread, stream = self._runtime, self._thread, self._stream
        if runtime is not None:
            runtime.stop()
        if thread is not None:
            thread.join(timeout=4)
        self._last_stats = self._current_stats()
        if stream is not None:
            stream.close()
        self._runtime = None
        self._thread = None
        self._stream = None
        self._generation = 0

    def latest_frame(self) -> PointCloud | None:
        if self._stream is None:
            return None
        frame = self._stream.broker.wait_after(self._generation, timeout=0)
        if frame is None:
            return None
        self._generation = frame.generation
        points = np.frombuffer(frame.payload, dtype=ET30X_POINT_DTYPE)
        return PointCloud(points)

    def stats(self) -> dict[str, Any]:
        if self._runtime is None and self._stream is None:
            return dict(self._last_stats)
        return self._current_stats()

    def _current_stats(self) -> dict[str, Any]:
        runtime_stats = self._runtime.stats if self._runtime is not None else None
        viewer_stats = self._stream.stats if self._stream is not None else None
        return {
            "received_packets": getattr(runtime_stats, "pointcloud_packets", 0),
            "latest_frame_points": getattr(viewer_stats, "latest_point_count", 0),
            "latest_frame_slots": (
                self._correction.channel_count * 2416
                if getattr(viewer_stats, "latest_point_count", 0)
                else 0
            ),
            "sequence_gaps": 0,
            "dropped_incomplete_frames": getattr(viewer_stats, "incomplete_frames", 0),
            "parse_errors": getattr(viewer_stats, "parse_errors", 0),
            "replaced_display_frames": getattr(viewer_stats, "decode_queue_replacements", 0),
            "completed_frames": getattr(viewer_stats, "completed_frames", 0),
            "decode_ms": getattr(viewer_stats, "latest_decode_ms", 0.0),
            "runtime_error": self._runtime_error,
        }

    def _run(self) -> None:
        try:
            assert self._runtime is not None
            self._runtime.run()
        except RuntimeError as exc:
            self._runtime_error = str(exc)
