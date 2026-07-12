import socket
import struct
import tempfile
import unittest
from pathlib import Path

from replay_pcap import read_udp_datagrams, replay


def make_udp_frame(payload: bytes, source_port: int, destination_port: int) -> bytes:
    ethernet = b"\x00" * 12 + struct.pack("!H", 0x0800)
    udp_length = 8 + len(payload)
    ip_header = struct.pack(
        "!BBHHHBBH4s4s",
        0x45,
        0,
        20 + udp_length,
        0,
        0,
        64,
        socket.IPPROTO_UDP,
        0,
        socket.inet_aton("10.221.5.205"),
        socket.inet_aton("10.221.5.52"),
    )
    udp_header = struct.pack("!HHHH", source_port, destination_port, udp_length, 0)
    return ethernet + ip_header + udp_header + payload


class ReplayPcapTests(unittest.TestCase):
    def write_capture(self, directory: str, frames: list[tuple[int, int, bytes]]) -> Path:
        path = Path(directory) / "capture.pcap"
        with path.open("wb") as stream:
            stream.write(struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
            for seconds, microseconds, frame in frames:
                stream.write(struct.pack("<IIII", seconds, microseconds, len(frame), len(frame)))
                stream.write(frame)
        return path

    def test_reads_udp_payload_and_timestamps(self) -> None:
        frames = [
            (100, 250_000, make_udp_frame(b"first", 10000, 7505)),
            (100, 350_000, make_udp_frame(b"second", 10000, 7505)),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_capture(directory, frames)
            datagrams = list(read_udp_datagrams(path))

        self.assertEqual([item.payload for item in datagrams], [b"first", b"second"])
        self.assertEqual(datagrams[0].source_ip, "10.221.5.205")
        self.assertEqual(datagrams[0].destination_port, 7505)
        self.assertAlmostEqual(datagrams[1].timestamp - datagrams[0].timestamp, 0.1)

    def test_replay_sends_payloads_and_reports_timing(self) -> None:
        frames = [
            (100, 250_000, make_udp_frame(b"first", 10000, 7505)),
            (100, 350_000, make_udp_frame(b"second", 10000, 7505)),
        ]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
            receiver.bind(("127.0.0.1", 0))
            receiver.settimeout(1)
            with tempfile.TemporaryDirectory() as directory:
                result = replay(
                    self.write_capture(directory, frames),
                    host="127.0.0.1",
                    port=receiver.getsockname()[1],
                    speed=1000,
                    source_port_filter=10000,
                    destination_port_filter=7505,
                    max_packets=None,
                    bind_ip=None,
                )
            payloads = [receiver.recv(64), receiver.recv(64)]

        self.assertEqual(payloads, [b"first", b"second"])
        self.assertEqual(result.sent, 2)
        self.assertAlmostEqual(result.capture_duration, 0.1)
        self.assertAlmostEqual(result.target_duration, 0.0001)
        self.assertGreaterEqual(result.wall_duration, 0)

    def test_rejects_zero_packet_limit(self) -> None:
        with self.assertRaisesRegex(ValueError, "max_packets"):
            replay(
                Path("unused.pcap"),
                host="127.0.0.1",
                port=7505,
                speed=1,
                source_port_filter=None,
                destination_port_filter=None,
                max_packets=0,
                bind_ip=None,
            )

    def test_ignores_fragmented_ipv4_datagram(self) -> None:
        frame = bytearray(make_udp_frame(b"fragment", 10000, 7505))
        frame[20:22] = struct.pack("!H", 0x2000)
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_capture(directory, [(100, 0, bytes(frame))])
            self.assertEqual(list(read_udp_datagrams(path)), [])


if __name__ == "__main__":
    unittest.main()
