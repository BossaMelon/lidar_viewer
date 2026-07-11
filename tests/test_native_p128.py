import socket
import time
import unittest

import numpy as np


def make_packet(
    azimuths=(1000, 1100),
    distance=1000,
    reflectivity=42,
    *,
    motor_speed=0,
    azimuth_state_high=0,
    sequence=0,
):
    payload = bytearray(b"\xee\xff")
    payload.extend(bytes([1, 4, 0, 0, 128, len(azimuths)]))
    payload.extend(bytes([0, 4, 2, 0x07]))
    for azimuth in azimuths:
        payload.extend(int(azimuth).to_bytes(2, "little"))
        for channel in range(128):
            channel_distance = 0 if channel == 7 else distance + channel
            payload.extend(int(channel_distance).to_bytes(2, "little"))
            payload.append((reflectivity + channel) % 256)
    payload.extend(b"\x00" * 4)
    payload.extend(b"\x00" * 17)
    tail = bytearray(56)
    tail[10] = azimuth_state_high
    tail[12] = 0x37
    tail[13:15] = int(motor_speed).to_bytes(2, "little")
    tail[25] = 0x42
    tail[26:30] = int(sequence).to_bytes(4, "little")
    payload.extend(tail)
    return bytes(payload)


class NativePacketParserTest(unittest.TestCase):
    def test_parse_packet_returns_expected_xyzit_contract(self):
        from hesai_viewer import _p128_native

        payload = make_packet()
        timestamp = 123.456
        actual = _p128_native.parse_packet(payload, timestamp)

        self.assertEqual(
            actual.dtype.names,
            ("x", "y", "z", "intensity", "timestamp", "ring", "distance", "azimuth", "elevation"),
        )
        self.assertEqual(len(actual), 254)
        distance = 4.0
        pitch = np.deg2rad(14.44)
        yaw = np.deg2rad(13.26)
        expected = (
            distance * np.cos(pitch) * np.sin(yaw),
            distance * np.cos(pitch) * np.cos(yaw),
            distance * np.sin(pitch),
        )
        np.testing.assert_allclose(
            [actual["x"][0], actual["y"][0], actual["z"][0]],
            expected,
            rtol=1e-6,
            atol=3e-6,
        )
        self.assertEqual(int(actual["intensity"][0]), 42)
        np.testing.assert_allclose(actual["timestamp"], timestamp, rtol=0.0, atol=0.0)
        self.assertEqual(int(actual["ring"][0]), 0)
        self.assertAlmostEqual(float(actual["distance"][0]), 4.0, places=6)
        self.assertAlmostEqual(float(actual["azimuth"][0]), 13.257, places=3)
        self.assertAlmostEqual(float(actual["elevation"][0]), 14.436, places=3)

    def test_discards_protocol_status_distance_codes_below_75(self):
        from hesai_viewer import _p128_native

        payload = bytearray(make_packet())
        invalid_codes = (0, 1, 2, 3, 74)
        block_size = 2 + 128 * 3
        for block_index in range(2):
            channels_start = 12 + block_index * block_size + 2
            for channel, code in enumerate(invalid_codes):
                offset = channels_start + channel * 3
                payload[offset : offset + 2] = code.to_bytes(2, "little")
            minimum_valid_offset = channels_start + len(invalid_codes) * 3
            payload[minimum_valid_offset : minimum_valid_offset + 2] = (75).to_bytes(2, "little")

        actual = _p128_native.parse_packet(bytes(payload), 1.0)
        distances = np.sqrt(actual["x"] ** 2 + actual["y"] ** 2 + actual["z"] ** 2)

        self.assertEqual(len(actual), 2 * (128 - len(invalid_codes) - 1))
        self.assertGreaterEqual(float(np.min(distances)), 0.3 - 1e-6)
        self.assertTrue(np.any(np.isclose(distances, 0.3, atol=1e-6)))

    def test_applies_existing_converter_firing_time_compensation_from_packet_tail(self):
        from hesai_viewer import _p128_native

        uncompensated = _p128_native.parse_packet(make_packet(motor_speed=0), 1.0)
        compensated = _p128_native.parse_packet(make_packet(motor_speed=600), 1.0)

        xy_change = np.maximum(
            np.abs(compensated["x"] - uncompensated["x"]),
            np.abs(compensated["y"] - uncompensated["y"]),
        )
        self.assertGreater(float(np.max(xy_change)), 1e-7)

    def test_applies_per_block_azimuth_state_from_packet_tail(self):
        from hesai_viewer import _p128_native

        state_zero = _p128_native.parse_packet(
            make_packet(motor_speed=600, azimuth_state_high=0x00), 1.0
        )
        block_one_state_one = _p128_native.parse_packet(
            make_packet(motor_speed=600, azimuth_state_high=0x40), 1.0
        )

        self.assertGreater(
            float(np.max(np.abs(state_zero["x"][:127] - block_one_state_one["x"][:127]))),
            1e-7,
        )

    def test_rejects_truncated_tail_and_wrong_protocol_version(self):
        from hesai_viewer import _p128_native

        with self.assertRaises(ValueError):
            _p128_native.parse_packet(make_packet()[:-1], 1.0)
        wrong_version = bytearray(make_packet())
        wrong_version[3] = 3
        with self.assertRaises(ValueError):
            _p128_native.parse_packet(bytes(wrong_version), 1.0)

    def test_synthetic_parser_sustains_more_than_10000_packets_per_second(self):
        from hesai_viewer import _p128_native

        payload = make_packet(motor_speed=600)
        packet_count = 10000
        start = time.perf_counter()
        for _ in range(packet_count):
            _p128_native.parse_packet(payload, 1.0)
        rate = packet_count / (time.perf_counter() - start)

        self.assertGreater(rate, 10000.0)


class NativeFrameAssemblerTest(unittest.TestCase):
    def test_discards_initial_partial_scan_and_emits_every_point_in_complete_scan(self):
        from hesai_viewer import _p128_native

        assembler = _p128_native.FrameAssembler()

        self.assertIsNone(assembler.add_packet(make_packet((25000, 26000)), 1.0))
        self.assertIsNone(assembler.add_packet(make_packet((27000, 8300)), 2.0))
        self.assertIsNone(assembler.add_packet(make_packet((10000, 20000)), 3.0))
        frame = assembler.add_packet(make_packet((27000, 8300)), 4.0)

        self.assertIsNotNone(frame)
        self.assertEqual(
            frame.dtype.names,
            ("x", "y", "z", "intensity", "timestamp", "ring", "distance", "azimuth", "elevation"),
        )
        self.assertEqual(len(frame), 4 * 127)
        self.assertEqual(assembler.stats()["completed_frames"], 1)
        self.assertEqual(assembler.stats()["latest_frame_blocks"], 4)


class NativeReceiverTest(unittest.TestCase):
    def test_receives_udp_and_publishes_complete_frame_once(self):
        from hesai_viewer import _p128_native

        port = _free_udp_port()
        receiver = _p128_native.Receiver(port)
        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        receiver.start()
        try:
            for sequence, azimuths in enumerate(
                ((25000, 26000), (27000, 8300), (10000, 20000), (27000, 8300))
            ):
                sender.sendto(make_packet(azimuths, sequence=sequence), ("127.0.0.1", port))

            deadline = time.monotonic() + 2.0
            frame = None
            while frame is None and time.monotonic() < deadline:
                frame = receiver.latest_frame()
                if frame is None:
                    time.sleep(0.01)

            self.assertIsNotNone(frame)
            self.assertEqual(len(frame), 4 * 127)
            self.assertIsNone(receiver.latest_frame())
            stats = receiver.stats()
            self.assertEqual(stats["received_packets"], 4)
            self.assertEqual(stats["parsed_packets"], 4)
            self.assertEqual(stats["parse_errors"], 0)
            self.assertEqual(stats["completed_frames"], 1)
            self.assertEqual(stats["latest_frame_blocks"], 4)
            self.assertGreater(stats["receive_buffer_bytes"], 0)
        finally:
            receiver.stop()
            sender.close()

    def test_sequence_gap_discards_incomplete_scan(self):
        from hesai_viewer import _p128_native

        port = _free_udp_port()
        receiver = _p128_native.Receiver(port)
        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        receiver.start()
        try:
            packets = (
                (0, (25000, 26000)),
                (1, (27000, 8300)),
                (2, (10000, 20000)),
                (4, (27000, 8300)),
                (5, (10000, 20000)),
                (6, (27000, 8300)),
            )
            for sequence, azimuths in packets:
                sender.sendto(make_packet(azimuths, sequence=sequence), ("127.0.0.1", port))

            frame = _wait_for_frame(receiver)
            self.assertIsNotNone(frame)
            self.assertEqual(len(frame), 4 * 127)
            stats = receiver.stats()
            self.assertEqual(stats["sequence_gaps"], 1)
            self.assertEqual(stats["dropped_incomplete_frames"], 1)
            self.assertEqual(stats["completed_frames"], 1)
        finally:
            receiver.stop()
            sender.close()

    def test_restart_discards_previous_session_partial_frame(self):
        from hesai_viewer import _p128_native

        port = _free_udp_port()
        receiver = _p128_native.Receiver(port)
        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            receiver.start()
            sender.sendto(make_packet((27000, 8300), sequence=0), ("127.0.0.1", port))
            time.sleep(0.05)
            receiver.stop()

            receiver.start()
            sender.sendto(make_packet((10000, 20000), sequence=0), ("127.0.0.1", port))
            sender.sendto(make_packet((27000, 8300), sequence=1), ("127.0.0.1", port))
            time.sleep(0.05)
            self.assertIsNone(receiver.latest_frame())
            sender.sendto(make_packet((10000, 20000), sequence=2), ("127.0.0.1", port))
            sender.sendto(make_packet((27000, 8300), sequence=3), ("127.0.0.1", port))
            self.assertEqual(len(_wait_for_frame(receiver)), 4 * 127)
        finally:
            receiver.stop()
            sender.close()


class NativeSourceTest(unittest.TestCase):
    def test_wraps_native_frame_as_point_cloud_without_changing_points(self):
        from hesai_viewer.native_udp import P128NativeSource

        port = _free_udp_port()
        source = P128NativeSource(port)
        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        source.start()
        try:
            for sequence, azimuths in enumerate(
                ((25000, 26000), (27000, 8300), (10000, 20000), (27000, 8300))
            ):
                sender.sendto(make_packet(azimuths, sequence=sequence), ("127.0.0.1", port))

            deadline = time.monotonic() + 2.0
            point_cloud = None
            while point_cloud is None and time.monotonic() < deadline:
                point_cloud = source.latest_frame()
                if point_cloud is None:
                    time.sleep(0.01)

            self.assertIsNotNone(point_cloud)
            self.assertEqual(
                point_cloud.points.dtype.names,
                ("x", "y", "z", "intensity", "timestamp", "ring", "distance", "azimuth", "elevation"),
            )
            self.assertEqual(len(point_cloud.points), 4 * 127)
            self.assertEqual(source.stats()["completed_frames"], 1)
        finally:
            source.stop()
            sender.close()


def _free_udp_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _wait_for_frame(receiver, timeout=2.0):
    deadline = time.monotonic() + timeout
    frame = None
    while frame is None and time.monotonic() < deadline:
        frame = receiver.latest_frame()
        if frame is None:
            time.sleep(0.01)
    return frame


if __name__ == "__main__":
    unittest.main()
