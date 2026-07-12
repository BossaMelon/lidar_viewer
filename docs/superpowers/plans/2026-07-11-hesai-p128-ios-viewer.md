# Hesai P128 iOS Viewer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a landscape-only native iOS application that receives Hesai P128 UDP packets on port 7505, assembles complete scans, and renders every valid XYZI point at a target update rate of 10 FPS on an iPhone 13 Pro.

**Architecture:** SwiftUI owns lifecycle and the compact status overlay, an Objective-C++ bridge exposes a C++17 UDP receiver and P128 frame assembler, and MetalKit renders packed four-float point vertices. Complete frames move through a latest-frame double buffer so UDP reception never waits for rendering.

**Tech Stack:** iOS 17+, Swift 6, SwiftUI, MetalKit, Objective-C++, C++17, BSD UDP sockets, XCTest, Xcode 26.6, XcodeGen for reproducible project generation.

## Global Constraints

- Test device is iPhone 13 Pro running iOS 26.
- Minimum deployment target is iOS 17.0.
- The application is landscape-only and foreground-only.
- UDP binds all local interfaces on port 7505 and does not filter source IP.
- The renderer supports at least 200,000 points per frame with no intentional downsampling.
- Rendered vertices contain exactly four packed `float` values: x, y, z, intensity.
- The first release is Live-only. It includes point-size and field-color-map settings, but has no PCD reader, recorder, point selection, point filtering, source-IP input, or alternate mode.
- The lidar is powered off; only compilation, synthetic packet tests, synthetic rendering, simulator checks, and device checks not requiring lidar data can be completed.
- All Xcode CLI commands set `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` because the active developer directory currently points to Command Line Tools.

---

## File Structure

```text
project.yml                                      XcodeGen source of truth
HesaiViewer/Info.plist                           orientation and local-network declarations
HesaiViewer/HesaiViewerApp.swift                 SwiftUI app lifecycle
HesaiViewer/ViewerView.swift                     full-screen viewer and status overlay
HesaiViewer/ViewerViewModel.swift                receiver lifecycle and displayed metrics
HesaiViewer/Metal/MetalPointCloudView.swift      MTKView SwiftUI adapter and gestures
HesaiViewer/Metal/PointCloudRenderer.swift       Metal buffers, camera, and draw loop
HesaiViewer/Metal/PointCloudShaders.metal        point vertex and fragment shaders
HesaiViewer/Bridge/P128Bridge.h                  Objective-C API visible to Swift
HesaiViewer/Bridge/P128Bridge.mm                 bridge ownership and frame snapshots
HesaiViewer/Core/P128Types.hpp                   packed point and statistics types
HesaiViewer/Core/P128Parser.hpp/.cpp             packet validation and XYZI conversion
HesaiViewer/Core/FrameAssembler.hpp/.cpp         sequence validation and scan boundaries
HesaiViewer/Core/UdpReceiver.hpp/.cpp             socket thread and latest-frame buffer
HesaiViewerTests/P128PacketFixture.hpp            deterministic protocol 1.4 packets
HesaiViewerTests/P128ParserTests.mm               parser conversion tests
HesaiViewerTests/FrameAssemblerTests.mm           complete-frame and gap tests
HesaiViewerTests/P128BridgeTests.mm               bridge and replacement tests
HesaiViewerTests/PointCloudRendererTests.swift    buffer and camera-state tests
HesaiViewerUITests/HesaiViewerUITests.swift       synthetic launch and landscape smoke test
```

## Task 1: Reproducible iOS Project And Smoke Test

**Files:**
- Create: `project.yml`
- Create: `HesaiViewer/Info.plist`
- Create: `HesaiViewer/HesaiViewerApp.swift`
- Create: `HesaiViewer/ViewerView.swift`
- Create: `HesaiViewerTests/ProjectSmokeTests.swift`
- Create: `HesaiViewerUITests/HesaiViewerUITests.swift`
- Generate: `HesaiViewer.xcodeproj`

**Interfaces:**
- Produces: Xcode targets `HesaiViewer`, `HesaiViewerTests`, and `HesaiViewerUITests` with Swift/Objective-C++/C++17/Metal source support.

- [ ] **Step 1: Write the project smoke test**

```swift
import XCTest
@testable import HesaiViewer

final class ProjectSmokeTests: XCTestCase {
    func testApplicationModuleLoads() {
        XCTAssertEqual(AppConstants.udpPort, 7505)
        XCTAssertEqual(AppConstants.targetFramesPerSecond, 10)
    }
}
```

- [ ] **Step 2: Add the minimal app constants and root view**

```swift
import SwiftUI

enum AppConstants {
    static let udpPort: UInt16 = 7505
    static let targetFramesPerSecond = 10
}

@main
struct HesaiViewerApp: App {
    var body: some Scene {
        WindowGroup { ViewerView() }
    }
}
```

```swift
import SwiftUI

struct ViewerView: View {
    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            Text("Waiting for lidar data")
                .foregroundStyle(.white)
                .monospacedDigit()
        }
    }
}
```

- [ ] **Step 3: Define the XcodeGen project**

Create `project.yml` with iOS 17.0, bundle identifier `com.yuehao.hesaiviewer`, landscape-left/right orientation, Swift 6, C++17, bridging header `HesaiViewer/Bridge/P128Bridge.h`, Metal framework, and app/unit/UI-test targets. Set `INFOPLIST_FILE` to `HesaiViewer/Info.plist` and include `NSLocalNetworkUsageDescription` with value `Receives live point-cloud data from a Hesai lidar on your local network.`

- [ ] **Step 4: Generate the project**

Run:

```bash
brew install xcodegen
xcodegen generate
```

Expected: `HesaiViewer.xcodeproj` is created with three schemes/targets and no generation errors.

- [ ] **Step 5: Run the smoke test**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,name=iPhone 16 Pro' \
  -only-testing:HesaiViewerTests/ProjectSmokeTests
```

Expected: `TEST SUCCEEDED`.

- [ ] **Step 6: Commit**

```bash
git add project.yml HesaiViewer HesaiViewerTests HesaiViewerUITests HesaiViewer.xcodeproj
git commit -m "build: scaffold iOS viewer project"
```

## Task 2: P128 Packet Parser

**Files:**
- Create: `HesaiViewer/Core/P128Types.hpp`
- Create: `HesaiViewer/Core/P128Parser.hpp`
- Create: `HesaiViewer/Core/P128Parser.cpp`
- Create: `HesaiViewerTests/P128PacketFixture.hpp`
- Create: `HesaiViewerTests/P128ParserTests.mm`

**Interfaces:**
- Produces: `hesai::ParsedPacket P128Parser::parse(std::span<const uint8_t> payload, double receiveTime)`.
- Produces: packed `hesai::PointXYZI { float x; float y; float z; float intensity; }` with `static_assert(sizeof(PointXYZI) == 16)`.
- Produces: `ParsedPacket { uint32_t sequence; std::vector<ParsedBlock> blocks; }` where each block contains base azimuth and valid points.

- [ ] **Step 1: Write failing packet-contract tests**

Test a deterministic protocol 1.4 packet with two blocks and 128 channels per block. Assert:

```objective-c++
XCTAssertEqual(packet.sequence, 42u);
XCTAssertEqual(packet.blocks.size(), 2u);
XCTAssertEqual(packet.blocks[0].points.size(), 128u);
XCTAssertEqual(sizeof(hesai::PointXYZI), 16u);
XCTAssertEqualWithAccuracy(packet.blocks[0].points[0].intensity, 21.0f, 0.001f);
```

Also assert that raw distance values `0` and `74` are omitted while raw value `75` is retained.

- [ ] **Step 2: Run the parser tests and verify failure**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,name=iPhone 16 Pro' \
  -only-testing:HesaiViewerTests/P128ParserTests
```

Expected: compile failure because `P128Parser.hpp` does not exist.

- [ ] **Step 3: Implement strict packet layout validation**

Implement little-endian reads without unaligned pointer casts. Require marker `EE FF`, protocol `1.4`, 128 channels, two blocks, four-millimeter distance units, a sequence field, and an exact payload size derived from protocol flags. Throw `hesai::ParseError` for malformed packets.

- [ ] **Step 4: Implement calibrated XYZI conversion**

Port only the P128 elevation table, azimuth-offset table, and firing-time compensation used by the desktop native parser. Precompute 36,000 sine/cosine entries in the parser constructor. Convert valid measurements directly into `PointXYZI`; do not add ring, confidence, source IP, or per-point timestamp fields.

- [ ] **Step 5: Add rejection and compensation tests**

Assert that truncated packets and wrong protocol versions throw `ParseError`. Assert that changing motor speed and mode/state tail fields changes compensated XY values by the same expected tolerance as the desktop parser fixtures.

- [ ] **Step 6: Run parser tests**

Run the command from Step 2. Expected: all `P128ParserTests` pass under Address Sanitizer.

- [ ] **Step 7: Commit**

```bash
git add HesaiViewer/Core/P128Types.hpp HesaiViewer/Core/P128Parser.* \
  HesaiViewerTests/P128PacketFixture.hpp HesaiViewerTests/P128ParserTests.mm
git commit -m "feat: add native P128 packet parser"
```

## Task 3: Complete-Frame Assembly And Sequence Validation

**Files:**
- Create: `HesaiViewer/Core/FrameAssembler.hpp`
- Create: `HesaiViewer/Core/FrameAssembler.cpp`
- Create: `HesaiViewerTests/FrameAssemblerTests.mm`

**Interfaces:**
- Consumes: `hesai::ParsedPacket` from Task 2.
- Produces: `std::optional<hesai::CompletedFrame> FrameAssembler::add(ParsedPacket packet)`.
- Produces: `void FrameAssembler::reset()` and `FrameStatistics FrameAssembler::statistics() const`.
- `CompletedFrame` owns `std::vector<PointXYZI> points` and `uint64_t blockCount`.

- [ ] **Step 1: Write failing frame-boundary tests**

Feed blocks with azimuths `350, 355, 1, 5, 350, 1`. Assert the first partial rotation is discarded and the next wrap publishes exactly the points accumulated from `1, 5, 350`. Assert all points are present and ordered by packet/block/channel arrival.

- [ ] **Step 2: Write failing sequence-gap tests**

Feed packets with sequences `100, 101, 103`. Assert `sequenceGaps == 1`, the active scan is invalidated, and its next azimuth wrap increments `droppedScans` without publishing a frame.

- [ ] **Step 3: Implement frame assembly**

Treat `newAzimuth + 180 < previousAzimuth` as wraparound. Reserve 256,000 points for a new scan. Publish only synchronized, nonempty, valid scans. Do not use a fixed packet count as a frame boundary.

- [ ] **Step 4: Implement reset semantics**

`reset()` clears points, azimuth history, synchronization, expected sequence, and current-frame validity. Session counters restart at zero so frames can never span a receiver restart.

- [ ] **Step 5: Run tests**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,name=iPhone 16 Pro' \
  -only-testing:HesaiViewerTests/FrameAssemblerTests
```

Expected: all frame tests pass.

- [ ] **Step 6: Commit**

```bash
git add HesaiViewer/Core/FrameAssembler.* HesaiViewerTests/FrameAssemblerTests.mm
git commit -m "feat: assemble complete P128 scans"
```

## Task 4: UDP Receiver, Latest-Frame Buffer, And Objective-C++ Bridge

**Files:**
- Create: `HesaiViewer/Core/UdpReceiver.hpp`
- Create: `HesaiViewer/Core/UdpReceiver.cpp`
- Create: `HesaiViewer/Bridge/P128Bridge.h`
- Create: `HesaiViewer/Bridge/P128Bridge.mm`
- Create: `HesaiViewerTests/P128BridgeTests.mm`

**Interfaces:**
- Consumes: `P128Parser` and `FrameAssembler` from Tasks 2-3.
- Produces Objective-C class `HPReceiver` with `-initWithPort:`, `-startAndReturnError:`, `-stop`, `-takeLatestFrame`, and `-statistics`.
- Produces immutable `HPPointCloudFrame` with `NSData *vertices`, `NSUInteger pointCount`, and `uint64_t generation`.
- Produces immutable `HPReceiverStatistics` with packets, parseErrors, sequenceGaps, droppedScans, completedFrames, uiReplaced, and socketReceiveBufferBytes.

- [ ] **Step 1: Write bridge replacement tests**

Publish two synthetic complete frames before calling `takeLatestFrame`. Assert the returned generation is the second generation and `uiReplaced == 1`. Call `takeLatestFrame` again and assert it returns `nil`.

- [ ] **Step 2: Implement the thread-safe latest-frame slot**

Protect the latest `shared_ptr<const CompletedFrame>` with a mutex. Publishing replaces the previous unconsumed frame and increments `uiReplaced`. Taking moves the pointer out of the slot. No frame queue is created.

- [ ] **Step 3: Implement BSD UDP lifecycle**

Create `AF_INET/SOCK_DGRAM`, request a 4 MiB receive buffer, set a finite receive timeout, and bind `INADDR_ANY` at port 7505. The receive loop uses a fixed maximum-size byte buffer, monotonic receive time, and catches `ParseError` per packet. `stop()` sets an atomic flag, closes the socket, and joins the thread.

- [ ] **Step 4: Implement the Objective-C++ bridge**

Copy complete packed vertices into `NSData` without exposing C++ containers to Swift. Convert start failures into `NSError` with domain `HesaiViewer.Receiver`. Ensure `dealloc` calls `stop`.

- [ ] **Step 5: Add localhost UDP tests**

Bind `HPReceiver` to an ephemeral test port, send synthetic packets to `127.0.0.1`, wait up to two seconds for one complete frame, and assert point count and statistics. Restart the same receiver and prove a partial frame from the old session is not published.

- [ ] **Step 6: Run bridge tests with sanitizers separately**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,name=iPhone 16 Pro' \
  -only-testing:HesaiViewerTests/P128BridgeTests \
  -enableAddressSanitizer YES
```

Then rerun with `-enableAddressSanitizer NO -enableThreadSanitizer YES`. Expected: tests pass with no sanitizer findings.

- [ ] **Step 7: Commit**

```bash
git add HesaiViewer/Core/UdpReceiver.* HesaiViewer/Bridge \
  HesaiViewerTests/P128BridgeTests.mm
git commit -m "feat: receive P128 frames over UDP"
```

## Task 5: Metal Renderer And Stable Camera

**Files:**
- Create: `HesaiViewer/Metal/PointCloudShaders.metal`
- Create: `HesaiViewer/Metal/PointCloudRenderer.swift`
- Create: `HesaiViewer/Metal/MetalPointCloudView.swift`
- Create: `HesaiViewerTests/PointCloudRendererTests.swift`

**Interfaces:**
- Consumes: `HPPointCloudFrame.vertices`, packed as four floats per point.
- Produces: `PointCloudRenderer.update(frame:)`, `orbit(delta:)`, and `zoom(scale:)`.
- Produces: `MetalPointCloudView(frame:onPresented:)` for SwiftUI.

- [ ] **Step 1: Write failing renderer-state tests**

Create two 200,000-point synthetic frames. Update the renderer twice and assert the second buffer length is `200_000 * 16`, the camera matrix is unchanged across frame updates, and orbit/zoom are the only operations that mutate camera state.

- [ ] **Step 2: Implement shaders**

Use a vertex input `float4 positionAndIntensity`. Transform xyz by a uniform model-view-projection matrix, set point size to 2 pixels, and emit a white point color on black. Intensity remains packed but is not used for coloring in the first release.

- [ ] **Step 3: Implement dynamic Metal buffers**

Allocate shared buffers in powers of two and reuse them while capacity is sufficient. Copy the newest frame once per 10 FPS point-cloud update. Draw with `.point` and `vertexCount == pointCount`; never cap or stride the input.

- [ ] **Step 4: Implement fixed camera and gestures**

Initialize a stable landscape camera looking at the lidar origin. Do not fit or reset it when frame bounds change. Attach one-finger orbit and pinch zoom gestures to `MTKView`; clamp zoom to a usable finite range.

- [ ] **Step 5: Run renderer tests**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,name=iPhone 16 Pro' \
  -only-testing:HesaiViewerTests/PointCloudRendererTests
```

Expected: all renderer tests pass.

- [ ] **Step 6: Commit**

```bash
git add HesaiViewer/Metal HesaiViewerTests/PointCloudRendererTests.swift
git commit -m "feat: render full point clouds with Metal"
```

## Task 6: Live SwiftUI Screen, Metrics, And App Lifecycle

**Files:**
- Create: `HesaiViewer/ViewerViewModel.swift`
- Modify: `HesaiViewer/ViewerView.swift`
- Modify: `HesaiViewer/HesaiViewerApp.swift`
- Create: `HesaiViewerTests/ViewerViewModelTests.swift`

**Interfaces:**
- Consumes: `HPReceiver`, `HPPointCloudFrame`, and `MetalPointCloudView`.
- Produces: `@MainActor final class ViewerViewModel` with `start()`, `stop()`, `pollFrame()`, current frame, receiver state, and formatted metrics.

- [ ] **Step 1: Write failing lifecycle tests**

Inject a receiver protocol mock. Assert foreground activation calls start once, background transition calls stop once, reactivation starts a clean session, and a bind error produces a short nonmodal status string.

- [ ] **Step 2: Implement the view model**

Poll `takeLatestFrame` at 10 Hz on the main actor. Calculate displayed FPS from presentation timestamps, not packet arrival rate. Refresh cumulative native statistics with each poll. Stop the timer before stopping the receiver.

- [ ] **Step 3: Build the full-screen viewer**

Place `MetalPointCloudView` edge-to-edge on black. Overlay one compact top-leading monospaced line containing FPS, Points, Packets, Seq gaps, Dropped scans, Parse errors, and UI replaced. Show `Waiting for lidar data` only until a frame arrives and show receiver errors in the same overlay region.

- [ ] **Step 4: Wire scene phase lifecycle**

Use `@Environment(\.scenePhase)`. Start only for `.active`; stop for `.inactive` and `.background`. Disable idle sleep while active and restore it when stopped.

- [ ] **Step 5: Run view-model tests**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,name=iPhone 16 Pro' \
  -only-testing:HesaiViewerTests/ViewerViewModelTests
```

Expected: all lifecycle and metric tests pass.

- [ ] **Step 6: Commit**

```bash
git add HesaiViewer/HesaiViewerApp.swift HesaiViewer/ViewerView.swift \
  HesaiViewer/ViewerViewModel.swift HesaiViewerTests/ViewerViewModelTests.swift
git commit -m "feat: add live viewer lifecycle and metrics"
```

## Task 7: Synthetic Offline Mode For Automated Verification

**Files:**
- Create: `HesaiViewer/SyntheticPointSource.swift`
- Modify: `HesaiViewer/ViewerViewModel.swift`
- Modify: `HesaiViewerUITests/HesaiViewerUITests.swift`
- Create: `README.md`

**Interfaces:**
- Produces: launch-only test argument `--synthetic-points`; it is not exposed as an in-app mode or control.
- Produces: deterministic 200,000-point animated frames at 10 Hz for offline rendering validation.

- [ ] **Step 1: Write the failing UI smoke test**

Launch with `--synthetic-points`, rotate the simulator to landscape, wait for accessibility label `Point cloud active`, and assert the metrics label contains `Points: 200,000` and a nonzero FPS.

- [ ] **Step 2: Implement the synthetic source**

Generate a deterministic room-like cloud with floor, two walls, and concentric range arcs. Store packed `SIMD4<Float>` vertices and alter only a small moving cluster per generation. Publish exactly 200,000 points every 100 ms.

- [ ] **Step 3: Keep synthetic behavior test-only**

Select the synthetic source only when `ProcessInfo.processInfo.arguments` contains `--synthetic-points`. Normal launches always construct `HPReceiver(port: 7505)` and display no mode selector.

- [ ] **Step 4: Run the UI smoke test**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,name=iPhone 16 Pro' \
  -only-testing:HesaiViewerUITests/HesaiViewerUITests
```

Expected: `TEST SUCCEEDED`, the app remains landscape, and the renderer reports 200,000 points.

- [ ] **Step 5: Document build and run commands**

Document project generation, simulator tests, opening `HesaiViewer.xcodeproj`, selecting the physical iPhone 13 Pro, signing-team selection, local-network permission, port 7505, and the explicit limitation that live lidar behavior is not yet verified because the lidar is powered off.

- [ ] **Step 6: Commit**

```bash
git add HesaiViewer/SyntheticPointSource.swift HesaiViewer/ViewerViewModel.swift \
  HesaiViewerUITests/HesaiViewerUITests.swift README.md
git commit -m "test: add offline point cloud verification"
```

## Task 8: Full Offline Verification And Device Build

**Files:**
- Modify only files implicated by verification failures.

**Interfaces:**
- Produces: a buildable, tested offline iOS application and a precise list of pending live-lidar checks.

- [ ] **Step 1: Regenerate and verify a clean project**

```bash
xcodegen generate
git diff --exit-code HesaiViewer.xcodeproj
```

Expected: generated project matches the committed project.

- [ ] **Step 2: Run all simulator unit and UI tests**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,name=iPhone 16 Pro'
```

Expected: `TEST SUCCEEDED` with all parser, assembler, bridge, renderer, lifecycle, and UI tests passing.

- [ ] **Step 3: Run static analysis**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
xcodebuild analyze -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'generic/platform=iOS Simulator'
```

Expected: `ANALYZE SUCCEEDED` with no actionable findings.

- [ ] **Step 4: Build for the physical device architecture**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
xcodebuild build -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'generic/platform=iOS' CODE_SIGNING_ALLOWED=NO
```

Expected: `BUILD SUCCEEDED` for arm64 iOS.

- [ ] **Step 5: Run signed synthetic build on iPhone 13 Pro**

Select the user's development team in Xcode, install on the connected iPhone 13 Pro, launch with the synthetic point source from the test scheme, and inspect memory, orientation, gesture behavior, stable camera, foreground/background reset, and sustained 10 FPS presentation. Record actual device FPS and memory in `README.md`.

- [ ] **Step 6: Record pending live checks without claiming completion**

Add a `Live lidar validation pending` section listing destination IP setup, local-network permission, coherent 360/FOV geometry, approximately 10 scans per second at 600 RPM, expected point count for return mode/FOV, sequence gaps, dropped scans, socket receive buffer, Wi-Fi stability, and thermal behavior.

- [ ] **Step 7: Commit verified state**

```bash
git add .
git commit -m "chore: verify offline iOS viewer build"
```
