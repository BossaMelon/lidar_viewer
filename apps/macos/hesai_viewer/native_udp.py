from __future__ import annotations

from typing import Any

from hesai_viewer.point_cloud import PointCloud

try:
    from hesai_viewer import _p128_native
except ImportError as exc:  # pragma: no cover - exercised by CLI installation failures
    raise RuntimeError(
        "The native P128 extension is not built. Run: python setup.py build_ext --inplace"
    ) from exc


class P128NativeSource:
    def __init__(self, port: int) -> None:
        self.port = port
        self._receiver = _p128_native.Receiver(port)

    def start(self) -> None:
        self._receiver.start()

    def stop(self) -> None:
        self._receiver.stop()

    def latest_frame(self) -> PointCloud | None:
        points = self._receiver.latest_frame()
        if points is None:
            return None
        return PointCloud(points)

    def stats(self) -> dict[str, Any]:
        return dict(self._receiver.stats())
