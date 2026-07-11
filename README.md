# Hesai Viewer for iOS

Native landscape point-cloud viewer for Hesai P128 / Pandar128E3X lidar data.

## Current Features

- UDP reception on every local interface at port `7505`
- P128 UDP protocol 1.4 validation and sequence-gap detection
- calibrated XYZ conversion with firing-time angle compensation
- azimuth-wrap complete-scan assembly without fixed packet counts
- all valid `x`, `y`, `z`, `intensity`, and frame-relative `timestamp` points
- full Metal point rendering without intentional downsampling
- stable orbit/pinch camera and 0.5 m XYZ axes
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

The deployment target is iOS 17. The current device target is an iPhone 13 Pro running iOS 26. Select a personal development team in Xcode before installing on the phone, then keep the phone unlocked with Developer Mode enabled during the first install.

## Network Setup

Connect the lidar by Ethernet to the same LAN used by the iPhone. Set the lidar destination IP to the iPhone's current LAN address and destination port to `7505`. Disable wireless client isolation on the access point. The app requests local-network permission on first use.

## Offline Verification

The lidar is currently powered off. Launching the app with `--synthetic-points` supplies deterministic 200,000-point frames at 10 Hz for rendering and UI verification. This is a test launch argument, not an in-app alternate mode.

Host-side core checks:

```bash
clang++ -std=c++17 -O2 -Wall -Wextra -Wpedantic \
  HesaiViewerTests/HostP128CoreTests.cpp \
  HesaiViewer/Core/P128Parser.cpp HesaiViewer/Core/P128Converter.cpp \
  -o /tmp/hesai-host-core-tests && /tmp/hesai-host-core-tests
```

Verified on macOS 26.5.2 with Xcode 26.6 and the iOS 26.5 Simulator runtime:

- the complete Simulator app build succeeds;
- all 7 unit tests pass;
- both landscape UI tests pass;
- the synthetic renderer displays all 200,000 points at 10 FPS with no UI replacements;
- Xcode static analysis succeeds;
- the unsigned iOS arm64 device build succeeds.

The connected iPhone 13 Pro is paired, but the latest command-line install attempt could not mount its Developer Disk Image. Unlock the phone, confirm Developer Mode and trust prompts, then build once from Xcode before retrying command-line installation.

## Live Lidar Validation Pending

After the lidar is powered on, verify coherent geometry, approximately 10 complete scans per second at 600 RPM, point counts consistent with configured FOV and return mode, sustained zero sequence gaps on a healthy LAN, Wi-Fi stability, memory use, and device temperature. Offline checks do not prove these live conditions.
