#!/usr/bin/env python3

import argparse
import socket
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


@dataclass(frozen=True)
class UdpDatagram:
    timestamp: float
    source_ip: str
    source_port: int
    destination_ip: str
    destination_port: int
    payload: bytes


@dataclass(frozen=True)
class ReplayResult:
    sent: int
    capture_duration: float
    target_duration: float
    wall_duration: float
    maximum_lateness: float


def read_udp_datagrams(path: Path) -> Iterator[UdpDatagram]:
    with path.open("rb") as stream:
        global_header = stream.read(24)
        if len(global_header) != 24:
            raise ValueError("PCAP global header is incomplete")

        magic = global_header[:4]
        formats = {
            b"\xd4\xc3\xb2\xa1": ("<", 1_000_000),
            b"\xa1\xb2\xc3\xd4": (">", 1_000_000),
            b"\x4d\x3c\xb2\xa1": ("<", 1_000_000_000),
            b"\xa1\xb2\x3c\x4d": (">", 1_000_000_000),
        }
        if magic not in formats:
            raise ValueError("unsupported PCAP byte order or timestamp format")
        byte_order, timestamp_scale = formats[magic]
        network = struct.unpack(f"{byte_order}I", global_header[20:24])[0]
        if network != 1:
            raise ValueError(f"only Ethernet PCAP is supported, got link type {network}")

        packet_header = struct.Struct(f"{byte_order}IIII")
        while True:
            raw_header = stream.read(packet_header.size)
            if not raw_header:
                return
            if len(raw_header) != packet_header.size:
                raise ValueError("PCAP packet header is incomplete")
            seconds, fraction, captured_length, _ = packet_header.unpack(raw_header)
            frame = stream.read(captured_length)
            if len(frame) != captured_length:
                raise ValueError("PCAP packet data is incomplete")
            datagram = _decode_ethernet_udp(
                frame,
                seconds + fraction / timestamp_scale,
            )
            if datagram is not None:
                yield datagram


def _decode_ethernet_udp(frame: bytes, timestamp: float) -> UdpDatagram | None:
    if len(frame) < 14:
        return None
    offset = 14
    ether_type = struct.unpack("!H", frame[12:14])[0]
    while ether_type in (0x8100, 0x88A8):
        if len(frame) < offset + 4:
            return None
        ether_type = struct.unpack("!H", frame[offset + 2 : offset + 4])[0]
        offset += 4
    if ether_type != 0x0800 or len(frame) < offset + 20:
        return None

    version_and_length = frame[offset]
    if version_and_length >> 4 != 4:
        return None
    ip_header_length = (version_and_length & 0x0F) * 4
    if ip_header_length < 20 or len(frame) < offset + ip_header_length + 8:
        return None
    if frame[offset + 9] != socket.IPPROTO_UDP:
        return None
    flags_and_fragment_offset = struct.unpack("!H", frame[offset + 6 : offset + 8])[0]
    if flags_and_fragment_offset & 0x3FFF:
        return None

    udp_offset = offset + ip_header_length
    source_port, destination_port, udp_length, _ = struct.unpack(
        "!HHHH", frame[udp_offset : udp_offset + 8]
    )
    if udp_length < 8 or len(frame) < udp_offset + udp_length:
        return None
    return UdpDatagram(
        timestamp=timestamp,
        source_ip=socket.inet_ntoa(frame[offset + 12 : offset + 16]),
        source_port=source_port,
        destination_ip=socket.inet_ntoa(frame[offset + 16 : offset + 20]),
        destination_port=destination_port,
        payload=frame[udp_offset + 8 : udp_offset + udp_length],
    )


def replay(
    path: Path,
    host: str,
    port: int,
    speed: float,
    source_port_filter: int | None,
    destination_port_filter: int | None,
    max_packets: int | None,
    bind_ip: str | None,
) -> ReplayResult:
    if speed <= 0:
        raise ValueError("speed must be greater than zero")
    if max_packets is not None and max_packets <= 0:
        raise ValueError("max_packets must be greater than zero")
    sent = 0
    first_packet_time = None
    last_packet_time = None
    playback_start = None
    maximum_lateness = 0.0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp_socket:
        if bind_ip:
            udp_socket.bind((bind_ip, 0))
        for datagram in read_udp_datagrams(path):
            if source_port_filter is not None and datagram.source_port != source_port_filter:
                continue
            if (
                destination_port_filter is not None
                and datagram.destination_port != destination_port_filter
            ):
                continue
            if first_packet_time is None:
                first_packet_time = datagram.timestamp
                playback_start = time.monotonic()
            last_packet_time = datagram.timestamp
            target_elapsed = (datagram.timestamp - first_packet_time) / speed
            remaining = target_elapsed - (time.monotonic() - playback_start)
            if remaining > 0:
                time.sleep(remaining)
            maximum_lateness = max(
                maximum_lateness,
                time.monotonic() - playback_start - target_elapsed,
            )
            udp_socket.sendto(datagram.payload, (host, port))
            sent += 1
            if max_packets is not None and sent >= max_packets:
                break
    capture_duration = (
        last_packet_time - first_packet_time
        if first_packet_time is not None and last_packet_time is not None
        else 0.0
    )
    wall_duration = time.monotonic() - playback_start if playback_start is not None else 0.0
    return ReplayResult(
        sent=sent,
        capture_duration=capture_duration,
        target_duration=capture_duration / speed,
        wall_duration=wall_duration,
        maximum_lateness=maximum_lateness,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Replay UDP payloads from an Ethernet PCAP to a new destination."
    )
    parser.add_argument("pcap", type=Path)
    parser.add_argument("--host", required=True, help="iPhone or receiver IPv4 address")
    parser.add_argument("--port", type=int, default=7505)
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--source-port", type=int, default=10000)
    parser.add_argument("--captured-destination-port", type=int, default=7505)
    parser.add_argument("--max-packets", type=int)
    parser.add_argument("--bind-ip", help="local IPv4 address used to send packets")
    args = parser.parse_args()

    result = replay(
        path=args.pcap,
        host=args.host,
        port=args.port,
        speed=args.speed,
        source_port_filter=args.source_port,
        destination_port_filter=args.captured_destination_port,
        max_packets=args.max_packets,
        bind_ip=args.bind_ip,
    )
    print(
        f"Sent {result.sent:,} UDP datagrams to {args.host}:{args.port} "
        "(sender-side sendto success only)"
    )
    print(
        f"Capture span {result.capture_duration:.3f}s, "
        f"target {result.target_duration:.3f}s, wall {result.wall_duration:.3f}s, "
        f"maximum scheduler lateness {result.maximum_lateness * 1000:.1f}ms"
    )
    return 0 if result.sent else 1


if __name__ == "__main__":
    raise SystemExit(main())
