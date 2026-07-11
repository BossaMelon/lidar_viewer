# Hesai P128 iOS Viewer Design

## Goal

Build a native iOS application that receives live Hesai P128 UDP packets on port 7505, assembles complete scans, converts every valid return to XYZI points, and renders the full point cloud at a target of 10 FPS on an iPhone 13 Pro.

The first release is Live-only. It does not load PCD files, record packets, expose source-IP filtering, select individual points, filter points, or downsample points by default.

## Platform

- Test device: iPhone 13 Pro running iOS 26.
- Minimum deployment target: iOS 17.
- Orientation: landscape only.
- Runtime: foreground only. UDP reception stops when the app enters the background and restarts with a clean frame assembler when it returns to the foreground.
- Network: the lidar is wired to the same LAN as the iPhone; the iPhone receives the stream over Wi-Fi or a compatible Ethernet adapter.
- UDP listen address: all local interfaces on port 7505.

## Architecture

The application uses SwiftUI for application state and layout, MetalKit for point rendering, Objective-C++ for a narrow bridge, and C++17 for P128 packet parsing and frame assembly.

```text
P128 UDP packets
  -> UDPReceiver
  -> P128Core packet validation and XYZ conversion
  -> P128Core complete-frame assembler
  -> P128Bridge
  -> PointCloudStore double buffer
  -> MetalPointCloudView
  -> landscape SwiftUI viewer and status overlay
```

The C++ core has no dependency on Swift, Objective-C, iOS frameworks, pybind11, Python, Qt, or the desktop viewer. Protocol constants and behavior may be ported from the verified desktop implementation, but the iOS repository owns a small, focused implementation.

## Components

### P128Core

The pure C++ core:

- validates the P128 UDP marker, protocol version 1.4, packet layout, flags, and sequence field;
- locates body and tail CRC fields but, like Hesai SDK 2.0's UDP 1.4 parser, does not validate their values;
- rejects protocol status distance codes below raw value 75;
- applies the P128 elevation calibration, azimuth offsets, and firing-time angle compensation;
- outputs tightly packed `PointXYZIT` values containing five `float` fields: `x`, `y`, `z`, `intensity`, and receive `timestamp`;
- identifies complete scans from azimuth wraparound;
- discards the initial partial scan;
- ignores duplicate and out-of-order packets, and invalidates the current scan when forward sequence numbers show missing packets;
- reports packet, parse-error, sequence-gap, complete-frame, and dropped-scan counters.

Each rendered point occupies 20 bytes. Timestamps are stored per point so the viewer can map packet arrival time through the same active-field and color-map controls as the desktop viewer.

### UDPReceiver

`UDPReceiver` uses a BSD datagram socket bound to `0.0.0.0:7505`. It owns one receive thread and passes each datagram plus its monotonic receive time to `P128Core`.

The receiver:

- requests a multi-megabyte socket receive buffer;
- never filters by lidar source IP;
- treats malformed packets as parse errors without stopping reception;
- resets sequence and partial-frame state on every start;
- closes the socket and joins its thread on stop.

### P128Bridge

The Objective-C++ bridge exposes only lifecycle, latest-frame, and statistics operations to Swift. It owns the receiver and transfers complete frames through immutable frame snapshots. C++ exceptions are converted to explicit Objective-C errors or status values and do not cross the language boundary.

### PointCloudStore

The store uses producer/display double buffering. The receive thread publishes only complete frames. The render thread atomically takes the newest complete frame; if another complete frame replaces one that the renderer has not consumed, the store increments `UI replaced`.

Neither side waits for the other. This keeps UDP reception independent of Metal frame scheduling and prevents an unbounded frame queue.

### MetalPointCloudView

The renderer uses `MTKView`, an immutable-per-generation `MTLBuffer` containing packed XYZIT vertices, and a point-list draw call. It renders every valid point in the latest complete frame on a black background. Each new point-cloud generation receives a new buffer, so the CPU never overwrites data referenced by an in-flight GPU command.

The settings sheet controls point size, active field, color map, histogram, and mapping range. Point selection and point filtering are intentionally absent.

The initial camera is fixed and is not automatically reset when new frames arrive. Gestures support orbit and pinch zoom. Camera state remains stable for the lifetime of the viewer.

The render path must support at least 200,000 points per frame without intentional downsampling.

### SwiftUI Viewer

The application opens directly into the landscape live viewer. A compact status overlay shows:

- FPS;
- points in the current displayed frame;
- cumulative packets;
- sequence gaps;
- dropped scans;
- parse errors;
- UI-replaced frames;
- receiver state when waiting, stopped, or failed.

The settings sheet controls point size, active field, color map, histogram, and mapping range. The first release has no file picker, recording controls, point selection, point filtering, source-IP input, or alternate mode.

## Lifecycle And Permissions

The app declares local-network usage and explains that it receives point-cloud data from a lidar on the LAN. It binds after entering the foreground. Entering the background stops and resets the receiver. Returning to the foreground starts a new receiver session and discards any previous partial frame.

Permission denial, socket bind failure, and prolonged absence of packets appear as a short status message in the overlay. Repeated modal dialogs are not used.

## Testing Without A Powered Lidar

Development while the lidar is powered off is explicitly offline-only. Passing offline tests does not claim successful live-lidar integration.

The test suite includes:

- synthetic P128 version 1.4 packet fixtures;
- valid XYZI conversion checks;
- status-distance rejection;
- packet-size and protocol-version rejection;
- firing-time and per-block azimuth-state compensation checks;
- initial-partial-frame rejection and full-frame wraparound assembly;
- sequence-gap invalidation;
- start/stop session reset behavior;
- double-buffer replacement accounting;
- deterministic synthetic point-cloud rendering data.

The app is built for the iOS simulator and the physical iPhone 13 Pro. A synthetic animated point source validates Metal rendering, gestures, sustained 10 FPS presentation, foreground/background transitions, and memory stability. Address Sanitizer and Thread Sanitizer are run separately where supported.

## Acceptance Criteria

Offline development is complete only when:

- the app builds for simulator and iPhone 13 Pro;
- all C++ and Swift unit tests pass;
- the synthetic renderer displays at least 200,000 points per frame at a 10 FPS update rate;
- the camera never resets when a new frame is published;
- orbit and zoom gestures work in landscape;
- foreground/background transitions do not retain a partial scan;
- static analysis and sanitizer runs have no actionable findings.

Live integration remains pending until the P128 is powered on. Live acceptance requires a visually coherent point cloud, approximately 10 complete scans per second at 600 RPM, stable point counts consistent with the configured lidar FOV and return mode, and no sustained sequence gaps or dropped scans on a healthy LAN.
