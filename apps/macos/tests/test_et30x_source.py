from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
import unittest

import numpy as np

from lidar_viewer.et30x_udp import ET30XFrameSource


@dataclass(frozen=True)
class Endpoint:
    host_ip: str


@dataclass(frozen=True)
class Config:
    nm: Endpoint = Endpoint("nm-default")
    control: Endpoint = Endpoint("control-default")
    pointcloud: Endpoint = Endpoint("pointcloud-default")


class FakeCorrection:
    channel_count = 360

    @classmethod
    def load(cls, path):
        cls.loaded_path = path
        return cls()


class FakeBroker:
    def __init__(self):
        self.frame = None

    def wait_after(self, generation, timeout):
        if self.frame is None or self.frame.generation <= generation:
            return None
        return self.frame


class FakeStream:
    instances = []

    def __init__(self, correction):
        self.correction = correction
        self.broker = FakeBroker()
        self.stats = SimpleNamespace(
            latest_point_count=0,
            incomplete_frames=0,
            parse_errors=0,
            decode_queue_replacements=0,
            completed_frames=0,
            latest_decode_ms=0.0,
        )
        self.closed = False
        self.instances.append(self)

    def submit_datagram(self, payload, timestamp_ns):
        pass

    def close(self):
        self.closed = True


class FakeRuntime:
    instances = []

    def __init__(self, config, **kwargs):
        self.config = config
        self.kwargs = kwargs
        self.stats = SimpleNamespace(pointcloud_packets=0)
        self.stopped = False
        self.instances.append(self)

    def run(self):
        return self.stats

    def stop(self):
        self.stopped = True


class FailingRuntime(FakeRuntime):
    def run(self):
        raise RuntimeError("bind failed")


class ET30XSourceTests(unittest.TestCase):
    def setUp(self):
        FakeStream.instances.clear()
        FakeRuntime.instances.clear()
        self.adapter = SimpleNamespace(
            DEFAULT_CONFIG=Config(),
            ET30XCorrection=FakeCorrection,
            ET30XRuntime=FakeRuntime,
            LivePointCloudStream=FakeStream,
        )

    def test_source_starts_active_runtime_and_exposes_latest_xyzi_frame(self):
        source = ET30XFrameSource(
            correction_path=Path("device.acl"),
            nm_host_ip="10.127.2.101",
            control_host_ip="10.23.2.101",
            pointcloud_host_ip="10.24.2.101",
            adapter=self.adapter,
        )
        source.start()
        runtime = FakeRuntime.instances[0]
        stream = FakeStream.instances[0]
        vertices = np.array([[1, 2, 3, 4], [5, 6, 7, 8]], dtype="<f4")
        stream.broker.frame = SimpleNamespace(generation=1, payload=vertices.tobytes())
        stream.stats.latest_point_count = 2
        stream.stats.completed_frames = 1

        point_cloud = source.latest_frame()

        self.assertEqual(runtime.config.pointcloud.host_ip, "10.24.2.101")
        self.assertTrue(runtime.kwargs["send_control"])
        self.assertEqual(runtime.kwargs["mode"], "active")
        self.assertEqual(point_cloud.points.dtype.names, ("x", "y", "z", "intensity"))
        self.assertEqual(point_cloud.points[1].tolist(), (5.0, 6.0, 7.0, 8.0))
        self.assertEqual(source.stats()["latest_frame_slots"], 869_760)

        source.stop()
        self.assertTrue(runtime.stopped)
        self.assertTrue(stream.closed)
        self.assertEqual(source.stats()["completed_frames"], 1)
        self.assertEqual(source.stats()["latest_frame_points"], 2)

    def test_runtime_failure_is_exposed_in_stats(self):
        self.adapter.ET30XRuntime = FailingRuntime
        source = ET30XFrameSource(
            correction_path=Path("device.acl"),
            adapter=self.adapter,
        )

        source.start()
        source._thread.join(timeout=1)

        self.assertEqual(source.stats()["runtime_error"], "bind failed")
        source.stop()
        self.assertEqual(source.stats()["runtime_error"], "bind failed")


if __name__ == "__main__":
    unittest.main()
