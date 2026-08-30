# Lidar Viewer

Cross-platform real-time lidar point-cloud viewer. Hesai P128 / Pandar128E3X is the first supported sensor.

## Repository Layout

```text
lidar_viewer/
├── apps/
│   ├── macos/           # Python, PyQt, pybind11, and native P128 pipeline
│   └── ios/             # Swift, Metal, Objective-C++ bridge, and iOS tests
├── tools/
│   ├── udp_forwarder/   # Live UDP relay from Mac to iPhone
│   └── pcap_tools/      # Raw UDP PCAP replay utility
├── docs/
└── README.md
```

The Mac and iOS applications currently retain separate P128 C++ implementations. Their timestamp, point-layout, and sequence-restart semantics differ. Do not delete either implementation until a shared golden-PCAP differential test covers frame boundaries and point output.

## macOS Viewer

The macOS viewer is a Python application backed by a C++17 pybind11 extension.

```bash
cd apps/macos
uv sync
uv run lidar-viewer --port 7505
```

The native path performs P128 packet validation, sequence checking, frame assembly, calibration, firing-time compensation, and XYZ conversion. Live frames are rendered without intentional downsampling unless `--max-points` is supplied.

Diagnostics and tests:

```bash
cd apps/macos
uv run python tools/benchmark_native.py --seconds 10
uv run python -m unittest discover -s tests
```

### ET30X on macOS

ET30X uses the same native PyQt/OpenGL window and interactions as P128.  Its
AUTOSAR NM, SOME/IP-SD, Active/Standby control, complete-frame assembly, and ACL
conversion come from the separately installable `et30x-adapter` package.

The radar-facing Ethernet must expose real 802.1Q VLAN interfaces, not three
untagged aliases on the parent device. Validate the setup without sending
Active control:

```bash
.venv/bin/lidar-viewer --lidar et30x --network-check
```

Normal ET30X startup performs the same preflight before creating sockets. A
failed check prints the detected parent Ethernet device and copyable temporary
`ifconfig` commands, but the viewer never runs `sudo` or changes macOS network
settings itself.

For this workspace, install the adapter into the Mac viewer environment once:

```bash
cd apps/macos
uv pip install --python .venv/bin/python -e ../../../hesai/et30x_adapter
```

Then launch the native Mac window:

```bash
.venv/bin/lidar-viewer \
  --lidar et30x \
  --acknowledge-laser \
  --correction ../../../hesai/et30x/corrections/ET30X_3cce15020217_acl.dat
```

The viewer does not change VLANs, routes, DNS, or existing Mac network-service
settings. Closing the window requests an orderly runtime stop and sends the
ET30X Standby fallback before the process exits. P128 remains the default when
`--lidar` is omitted.

## iOS Viewer

The iOS app uses SwiftUI and Metal for display. P128 UDP reception and decoding are implemented in C++ and exposed through an Objective-C++ bridge.

```bash
cd apps/ios
xcodegen generate
open LidarViewer.xcodeproj
```

The deployment target is iOS 17. The app listens on UDP port `7505` by default; the port is editable in Settings.

Simulator tests:

```bash
cd apps/ios
xcodebuild test \
  -project LidarViewer.xcodeproj \
  -scheme LidarViewer \
  -destination 'platform=iOS Simulator,name=iPhone 13 Pro'
```

## UDP Forwarding

Build the standalone relay from the repository root:

```bash
clang++ -std=c++17 -O2 -Wall -Wextra -Wpedantic \
  tools/udp_forwarder/forward_udp.cpp \
  -o /tmp/lidar-forward-udp
```

Forward Mac UDP port `7505` to the iPhone's UDP port `7505`:

```bash
/tmp/lidar-forward-udp <iphone-ip> 7505 7505
```

Stop it with `Ctrl+C`.

## PCAP Replay

```bash
python3 tools/pcap_tools/replay_pcap.py captures/p128_live.pcap \
  --host <iphone-ip> \
  --port 7505 \
  --bind-ip <mac-lan-ip>
```

Run the PCAP utility tests:

```bash
python3 -m unittest discover -s tools/pcap_tools -p 'test_*.py'
```

## Shared Core Roadmap

Before extracting a common decoder, add a golden-PCAP differential test that compares both applications after timestamp normalization:

- packet acceptance and sequence handling;
- scan boundaries and block counts;
- point counts and intensity;
- XYZ within a defined tolerance;
- ring, distance, azimuth, and elevation where available.

Once those contracts agree, move protocol parsing, calibration, XYZ conversion, and frame assembly into a platform-neutral `core/`. Keep pybind11, Objective-C++, UI rendering, and application lifecycle code in their platform directories.
