# Hesai Viewer for iOS

Native landscape point-cloud viewer for Hesai P128 / Pandar128E3X lidar data.

## Current Features

- UDP reception on every local interface at port `7505`
- Wi-Fi IPv4 display and an editable, persistent UDP listening port in Settings
- P128 UDP protocol 1.4 structural validation and sequence-gap detection
- calibrated XYZ conversion with firing-time angle compensation
- azimuth-wrap complete-scan assembly without fixed packet counts
- all valid `x`, `y`, `z`, `intensity`, and frame-relative `timestamp` points
- full Metal point rendering without intentional downsampling
- fixed 10 m startup view with persistent one-finger orbit, two-finger pan, and pinch zoom
- simultaneous two-finger pan and pinch zoom, plus 0.5 m XYZ axes
- point-size control
- active-field mapping for `x`, `y`, `z`, `intensity`, and `timestamp`
- `solid`, `gray`, `jet`, `turbo`, `viridis`, `plasma`, `inferno`, `hot`, `cool`, and `red_blue` color maps
- histogram and adjustable color range
- FPS, points, packets, sequence gaps, dropped scans, parse errors, and UI-replaced statistics

Point selection and point filtering are intentionally not included.

## Generate The Project

```bash
cd /Users/yuehao.wang/mb/hesai/hesai_ios_viewer
xcodegen generate
open HesaiViewer.xcodeproj
```

The deployment target is iOS 17. The current device target is an iPhone 13 Pro running iOS 26. The generated project uses development team `7535N9FXDN`. Keep the phone unlocked with Developer Mode enabled during the first install, and trust the developer profile under Settings > General > VPN & Device Management when iOS requests it.

## Network Setup

Connect the lidar by Ethernet to the same LAN used by the iPhone. Open Settings to see the iPhone Wi-Fi address and current UDP listening port, then use those values as the lidar destination. The default port is `7505`; changing it restarts the receiver and persists across app launches. Disable wireless client isolation on the access point. The app requests local-network permission on first use.

## Recorded UDP Replay

Raw lidar packets can be captured once and replayed to the iPhone over Wi-Fi. Capture files are ignored by Git.

```bash
sudo tcpdump -i en11 -nn -s 0 -c 20000 \
  'udp src port 10000 and dst port 7505' \
  -w captures/p128_live.pcap
```

With the iPhone and Mac on the same Wi-Fi LAN, launch HesaiViewer on the phone and replay at the original packet timing:

```bash
python3 Tools/replay_pcap.py captures/p128_live.pcap \
  --host 192.168.50.183 \
  --port 7505 \
  --bind-ip 192.168.50.50
```

`--speed 2` replays twice as fast, and `--max-packets 1000` limits a test run. Each captured UDP payload is sent byte-for-byte without decoding or re-encoding, but the operating system creates new IP and UDP headers. The final report shows target duration, actual wall duration, and maximum scheduler lateness. `Sent` reports successful sender-side `sendto()` calls only; verify delivery using the packet counter in the iOS app.

Replay parser tests:

```bash
python3 -m unittest discover -s Tools -p 'test_*.py'
```

## Synthetic Verification

Launching the app with `--synthetic-points` supplies a deterministic 200,000-point room scene at 10 Hz for rendering and UI verification. This is a test launch argument, not an in-app alternate mode.

Host-side core checks:

```bash
clang++ -std=c++17 -O2 -Wall -Wextra -Wpedantic \
  HesaiViewerTests/HostP128CoreTests.cpp \
  HesaiViewer/Core/P128Parser.cpp HesaiViewer/Core/P128Converter.cpp \
  -o /tmp/hesai-host-core-tests && /tmp/hesai-host-core-tests
```

Verified on macOS 26.5.2 with Xcode 26.6 and the iOS 26.5 Simulator runtime:

- the complete Simulator app build succeeds;
- all 25 unit tests pass;
- all 3 landscape UI tests pass;
- the synthetic renderer displays all 200,000 room-scene points at 10 FPS with no UI replacements;
- Xcode static analysis succeeds;
- the signed iOS arm64 device build succeeds;
- the signed app installs successfully on the connected iPhone 13 Pro.

## Live Lidar Validation

A 20,000-packet, 18 MB P128 capture was recorded with zero kernel drops from `10.221.5.205:10000` to `10.221.5.52:7505`. The iPhone received all 20,000 packets at 0.1x replay speed and rendered a coherent 46,428-point final scan with zero sequence gaps, dropped scans, parse errors, or UI replacements. At the original approximately 124 Mbit/s capture rate, the current Wi-Fi path delivered 18,593 packets, so sustained live Wi-Fi transport still needs additional network tuning or a lower lidar data rate.
