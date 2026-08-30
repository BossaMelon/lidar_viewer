from __future__ import annotations

from dataclasses import dataclass
import json
import re
import subprocess
from typing import Callable, Sequence


@dataclass(frozen=True)
class NetworkInterface:
    name: str
    ipv4: tuple[str, ...]
    vlan_id: int | None
    parent: str | None
    active: bool


@dataclass(frozen=True)
class ET30XNetworkState:
    parent: str
    assignments: tuple[tuple[str, int, str], ...]

    def summary(self) -> str:
        rendered = ", ".join(f"VLAN {vlan} {ip}@{name}" for name, vlan, ip in self.assignments)
        return f"ET30X network ready on {self.parent}: {rendered}"


def parse_ifconfig(output: str) -> list[NetworkInterface]:
    parsed: list[NetworkInterface] = []
    name: str | None = None
    ipv4: list[str] = []
    vlan_id: int | None = None
    parent: str | None = None
    active = False

    def finish() -> None:
        nonlocal name, ipv4, vlan_id, parent, active
        if name is not None:
            parsed.append(NetworkInterface(name, tuple(ipv4), vlan_id, parent, active))
        name = None
        ipv4 = []
        vlan_id = None
        parent = None
        active = False

    for line in output.splitlines():
        header = re.match(r"^([^\s:]+):\s+flags=", line)
        if header:
            finish()
            name = header.group(1)
            continue
        if name is None:
            continue
        inet = re.match(r"^\s+inet\s+(\d+(?:\.\d+){3})\b", line)
        if inet:
            ipv4.append(inet.group(1))
        vlan = re.match(r"^\s+vlan:\s+(\d+)\s+parent interface:\s+(\S+)", line)
        if vlan:
            vlan_id = int(vlan.group(1))
            parent = vlan.group(2)
        if re.match(r"^\s+status:\s+active\s*$", line):
            active = True
    finish()
    return parsed


def _run(command: Sequence[str]) -> str:
    completed = subprocess.run(command, check=True, capture_output=True, text=True)
    return completed.stdout


def _ethernet_candidates(run: Callable[[Sequence[str]], str]) -> list[str]:
    try:
        report = json.loads(run(("/usr/sbin/system_profiler", "SPEthernetDataType", "-json")))
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return []
    return [
        name
        for item in report.get("SPEthernetDataType", [])
        if isinstance((name := item.get("spethernet_BSD_Device_Name")), str)
    ]


def check_et30x_network(
    *,
    nm_host_ip: str,
    control_host_ip: str,
    pointcloud_host_ip: str,
    run: Callable[[Sequence[str]], str] = _run,
) -> ET30XNetworkState:
    try:
        interfaces = parse_ifconfig(run(("/sbin/ifconfig", "-a")))
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"ET30X network preflight could not run ifconfig: {exc}") from exc

    expected = ((127, nm_host_ip), (23, control_host_ip), (24, pointcloud_host_ip))
    issues: list[str] = []
    assignments: list[tuple[str, int, str]] = []
    parents: set[str] = set()
    alias_parent: str | None = None
    alias_removals: list[tuple[str, str]] = []
    needs_configuration = False

    for vlan_id, host_ip in expected:
        owners = [interface for interface in interfaces if host_ip in interface.ipv4]
        if not owners:
            issues.append(f"{host_ip} is missing (expected VLAN {vlan_id})")
            needs_configuration = True
            continue
        owner = owners[0]
        if owner.vlan_id is None:
            alias_parent = owner.name
            alias_removals.append((owner.name, host_ip))
            issues.append(f"{host_ip} is an untagged alias on {owner.name}, not VLAN {vlan_id}")
            needs_configuration = True
            continue
        if owner.vlan_id != vlan_id:
            issues.append(f"{host_ip} is on VLAN {owner.vlan_id}, expected VLAN {vlan_id}")
            needs_configuration = True
            continue
        if owner.parent:
            parents.add(owner.parent)
        if not owner.active:
            issues.append(f"{owner.name} for VLAN {vlan_id} is not active")
            continue
        assignments.append((owner.name, vlan_id, host_ip))

    if len(parents) > 1:
        issues.append(f"ET30X VLANs have different parent interfaces: {', '.join(sorted(parents))}")

    if not issues and len(assignments) == len(expected):
        return ET30XNetworkState(next(iter(parents), "unknown"), tuple(assignments))

    candidates = _ethernet_candidates(run)
    parent = next(iter(parents), None) or alias_parent
    if parent is None and len(candidates) == 1:
        parent = candidates[0]

    lines = ["ET30X network preflight failed:"]
    lines.extend(f"- {issue}" for issue in issues)
    if parent and needs_configuration:
        lines.extend(("", f"Radar-facing Ethernet detected as {parent}. Configure real 802.1Q VLAN interfaces:"))
        for interface, host_ip in alias_removals:
            lines.append(f"sudo ifconfig {interface} -alias {host_ip}")
        for index, (vlan_id, host_ip) in enumerate(expected):
            lines.extend(
                (
                    f"sudo ifconfig vlan{index} create",
                    f"sudo ifconfig vlan{index} vlan {vlan_id} vlandev {parent}",
                    f"sudo ifconfig vlan{index} inet {host_ip} netmask 255.255.255.0 up",
                )
            )
    elif parent:
        lines.extend(
            (
                "",
                f"VLAN configuration exists, but the physical link on {parent} is inactive.",
                "Check the connection-box power and Ethernet cable; no VLAN recreation is needed.",
            )
        )
    else:
        lines.append("Could not identify one radar-facing Ethernet interface.")
    lines.append("The viewer did not modify network settings or send Active control.")
    raise RuntimeError("\n".join(lines))
