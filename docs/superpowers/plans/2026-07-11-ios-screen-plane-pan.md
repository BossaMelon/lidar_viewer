# iOS Screen-Plane Pan Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add stable two-finger screen-plane translation to the live iOS P128 viewer while preserving one-finger orbit and pinch zoom.

**Architecture:** Extend `CameraState` with a world-space focus point and make `PointCloudRenderer` convert screen deltas into camera-relative world displacement. Isolate recognizer construction and simultaneous-recognition policy in `MetalPointCloudView.Coordinator` so gesture wiring is directly testable.

**Tech Stack:** Swift 6, SwiftUI, UIKit gesture recognizers, MetalKit, XCTest, iOS 17+

## Global Constraints

- The app remains Live-only.
- Point selection and point filtering remain absent.
- One-finger drag orbits, two-finger drag translates, and pinch zooms.
- Two-finger translation and pinch may recognize simultaneously.
- New point-cloud frames must not reset camera yaw, pitch, distance, or focus.
- All valid XYZIT points remain rendered without intentional downsampling.

---

### Task 1: Camera Screen-Plane Translation

**Files:**
- Modify: `HesaiViewer/Metal/PointCloudRenderer.swift`
- Create: `HesaiViewerTests/CameraTranslationTests.swift`

**Interfaces:**
- Consumes: `CameraState.yaw`, `CameraState.pitch`, `CameraState.distance`, and the current `MTKView` viewport size.
- Produces: `CameraState.focus: SIMD3<Float>` and `PointCloudRenderer.translate(delta:viewportSize:)`.

- [ ] **Step 1: Write failing camera translation tests**

Add tests that create a renderer, record its initial camera, call translation, and verify camera-relative direction, distance scaling, and state persistence:

```swift
import simd

func testScreenPlaneTranslationMovesFocusOppositeRenderedDrag() throws {
    let renderer = try makeRenderer()
    let initial = renderer.camera
    renderer.translate(delta: CGSize(width: 100, height: 0), viewportSize: CGSize(width: 800, height: 400))

    let right = SIMD3<Float>(cos(initial.yaw), -sin(initial.yaw), 0)
    let focusDelta = renderer.camera.focus - initial.focus
    XCTAssertLessThan(simd_dot(focusDelta, right), 0)
    XCTAssertEqual(simd_dot(focusDelta, initial.screenUp), 0, accuracy: 0.0001)
}

func testTranslationScaleTracksCameraDistance() throws {
    let near = try makeRenderer()
    let far = try makeRenderer()
    far.zoom(scale: 0.5)
    near.translate(delta: CGSize(width: 50, height: 0), viewportSize: CGSize(width: 800, height: 400))
    far.translate(delta: CGSize(width: 50, height: 0), viewportSize: CGSize(width: 800, height: 400))
    XCTAssertEqual(simd_length(far.camera.focus), simd_length(near.camera.focus) * 2, accuracy: 0.001)
}

func testFrameReplacementDoesNotResetTranslatedCamera() throws {
    let renderer = try makeRenderer()
    renderer.translate(delta: CGSize(width: 30, height: -20), viewportSize: CGSize(width: 800, height: 400))
    let translated = renderer.camera
    renderer.update(frame: makeFrame(points: [RenderPoint(x: 1, y: 2, z: 3, intensity: 4, timestamp: 0)], generation: 9))
    XCTAssertEqual(renderer.camera, translated)
}

private func makeRenderer() throws -> PointCloudRenderer {
    let device = try XCTUnwrap(MTLCreateSystemDefaultDevice())
    let view = MTKView(frame: .zero, device: device)
    return try XCTUnwrap(PointCloudRenderer(view: view))
}
```

- [ ] **Step 2: Run tests and verify failure**

Run:

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcodebuild test \
  -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,id=5D5ED413-C7B4-4F33-8A67-DAC9DB6C4399' \
  -only-testing:HesaiViewerTests/CameraTranslationTests
```

Expected: compilation fails because `focus`, `screenUp`, or `translate(delta:viewportSize:)` does not exist.

- [ ] **Step 3: Implement camera-relative translation**

Extend camera state and renderer:

```swift
struct CameraState: Equatable {
    var yaw: Float = -.pi / 4
    var pitch: Float = -.pi / 3
    var distance: Float = 8
    var focus = SIMD3<Float>.zero

    var screenRight: SIMD3<Float> {
        SIMD3(cos(yaw), -sin(yaw), 0)
    }

    var screenUp: SIMD3<Float> {
        SIMD3(cos(pitch) * sin(yaw), cos(pitch) * cos(yaw), -sin(pitch))
    }
}

func translate(delta: CGSize, viewportSize: CGSize) {
    guard viewportSize.height > 0 else { return }
    let worldPerPixel = 2 * camera.distance * tan(Float.pi / 6) / Float(viewportSize.height)
    camera.focus -= camera.screenRight * Float(delta.width) * worldPerPixel
    camera.focus += camera.screenUp * Float(delta.height) * worldPerPixel
}
```

Update `viewMatrix(camera:)` to multiply by a translation of `-camera.focus` after the existing camera rotation and distance transform.

- [ ] **Step 4: Run renderer tests**

Run the command from Step 2. Expected: all `CameraTranslationTests` pass.

- [ ] **Step 5: Commit camera translation**

```bash
git add HesaiViewer/Metal/PointCloudRenderer.swift HesaiViewerTests/CameraTranslationTests.swift HesaiViewer.xcodeproj/project.pbxproj
git commit -m "feat: add camera screen-plane translation"
```

### Task 2: Two-Finger Gesture Wiring

**Files:**
- Modify: `HesaiViewer/Metal/MetalPointCloudView.swift`
- Test: `HesaiViewerTests/MetalPointCloudViewTests.swift`
- Modify: `HesaiViewer.xcodeproj/project.pbxproj` only through `xcodegen generate` if the new test is not auto-included.

**Interfaces:**
- Consumes: `PointCloudRenderer.orbit(delta:)`, `translate(delta:viewportSize:)`, and `zoom(scale:)`.
- Produces: `Coordinator.installGestures(on:)`, one-touch orbit pan, two-touch translation pan, pinch zoom, and simultaneous translation/pinch recognition.

- [ ] **Step 1: Write failing recognizer tests**

Create `MetalPointCloudViewTests.swift`:

```swift
import MetalKit
import XCTest
@testable import HesaiViewer

@MainActor
final class MetalPointCloudViewTests: XCTestCase {
    func testGestureTouchCountsMatchInteractionMap() {
        let view = MTKView()
        let coordinator = MetalPointCloudView.Coordinator()
        coordinator.installGestures(on: view)
        let pans = view.gestureRecognizers?.compactMap { $0 as? UIPanGestureRecognizer } ?? []
        XCTAssertEqual(pans.map(\.minimumNumberOfTouches).sorted(), [1, 2])
        XCTAssertEqual(pans.map(\.maximumNumberOfTouches).sorted(), [1, 2])
        XCTAssertEqual(view.gestureRecognizers?.compactMap { $0 as? UIPinchGestureRecognizer }.count, 1)
    }

    func testTranslationAndPinchMayRecognizeTogether() throws {
        let view = MTKView()
        let coordinator = MetalPointCloudView.Coordinator()
        coordinator.installGestures(on: view)
        let translation = try XCTUnwrap(view.gestureRecognizers?.compactMap { $0 as? UIPanGestureRecognizer }.first { $0.minimumNumberOfTouches == 2 })
        let pinch = try XCTUnwrap(view.gestureRecognizers?.compactMap { $0 as? UIPinchGestureRecognizer }.first)
        XCTAssertTrue(coordinator.gestureRecognizer(translation, shouldRecognizeSimultaneouslyWith: pinch))
    }
}
```

- [ ] **Step 2: Run tests and verify failure**

Run:

```bash
xcodegen generate
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcodebuild test \
  -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,id=5D5ED413-C7B4-4F33-8A67-DAC9DB6C4399' \
  -only-testing:HesaiViewerTests/MetalPointCloudViewTests
```

Expected: compilation fails because `installGestures(on:)` and the delegate policy do not exist.

- [ ] **Step 3: Implement recognizers and delegate policy**

Make `Coordinator` conform to `UIGestureRecognizerDelegate`. Add one-touch orbit and two-touch translation recognizers, set their delegate, and retain pinch:

```swift
func installGestures(on view: MTKView) {
    let orbit = UIPanGestureRecognizer(target: self, action: #selector(orbit(_:)))
    orbit.minimumNumberOfTouches = 1
    orbit.maximumNumberOfTouches = 1
    let translation = UIPanGestureRecognizer(target: self, action: #selector(translate(_:)))
    translation.minimumNumberOfTouches = 2
    translation.maximumNumberOfTouches = 2
    let pinch = UIPinchGestureRecognizer(target: self, action: #selector(pinch(_:)))
    for recognizer in [orbit, translation, pinch] {
        recognizer.delegate = self
        view.addGestureRecognizer(recognizer)
    }
}

@objc private func translate(_ recognizer: UIPanGestureRecognizer) {
    guard let view = recognizer.view else { return }
    let delta = recognizer.translation(in: view)
    renderer?.translate(delta: CGSize(width: delta.x, height: delta.y), viewportSize: view.bounds.size)
    recognizer.setTranslation(.zero, in: view)
}

func gestureRecognizer(
    _ gestureRecognizer: UIGestureRecognizer,
    shouldRecognizeSimultaneouslyWith otherGestureRecognizer: UIGestureRecognizer
) -> Bool {
    let pair = [gestureRecognizer, otherGestureRecognizer]
    return pair.contains { $0 is UIPinchGestureRecognizer }
        && pair.contains { ($0 as? UIPanGestureRecognizer)?.minimumNumberOfTouches == 2 }
}
```

Update `makeUIView` to call `context.coordinator.installGestures(on: view)`. Orbit consumes incremental translation with `setTranslation(.zero, in:)` just like translation.

- [ ] **Step 4: Run gesture and full test suites**

Run the selected gesture tests, then the complete simulator suite. Expected: gesture tests, all unit tests, and both UI tests pass.

- [ ] **Step 5: Commit gesture wiring**

```bash
git add HesaiViewer/Metal/MetalPointCloudView.swift HesaiViewerTests/MetalPointCloudViewTests.swift HesaiViewer.xcodeproj/project.pbxproj
git commit -m "feat: add two-finger point-cloud pan"
```

### Task 3: Device Verification and Documentation

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: signed `HesaiViewer.app`, recorded `captures/p128_live_20260711.pcap`, and iPhone UDP port `7505`.
- Produces: verified physical-device gesture behavior and documented touch map.

- [ ] **Step 1: Build and install the signed app**

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcodebuild build \
  -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS,name=yPhone' -allowProvisioningUpdates \
  -derivedDataPath /tmp/HesaiViewerSignedDerived
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcrun devicectl device install app \
  --device yPhone /tmp/HesaiViewerSignedDerived/Build/Products/Debug-iphoneos/HesaiViewer.app
```

Expected: signed build and install succeed.

- [ ] **Step 2: Replay recorded P128 traffic**

```bash
python3 Tools/replay_pcap.py captures/p128_live_20260711.pcap \
  --host 192.168.50.183 --port 7505 --bind-ip 192.168.50.50 --speed 0.1
```

Expected: the app receives all 20,000 packets and renders the coherent 46,428-point final scan with zero parse errors.

- [ ] **Step 3: Verify touch behavior on the physical device**

Confirm one-finger orbit, two-finger horizontal and vertical translation, pinch zoom, simultaneous two-finger translate/pinch, and unchanged camera pose while subsequent complete scans arrive. Confirm no gesture causes automatic reset or changes point count.

- [ ] **Step 4: Update README**

Add this exact interaction map to the feature and usage sections:

```markdown
- one-finger drag orbits the camera;
- two-finger drag translates along the current screen plane;
- pinch zooms; translation and pinch can operate simultaneously;
- camera pose remains stable as live frames arrive.
```

- [ ] **Step 5: Run final quality gates and commit**

Run `xcodebuild analyze`, the full simulator test suite, both host C++ test binaries, and `python3 -m unittest discover -s Tools -p 'test_*.py'`. Expected: every command succeeds.

```bash
git add README.md
git commit -m "docs: document iOS point-cloud gestures"
```
