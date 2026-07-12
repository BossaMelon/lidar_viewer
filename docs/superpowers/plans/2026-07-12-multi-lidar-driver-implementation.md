# Multi-Lidar Driver Architecture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Lidar Viewer vendor-neutral, compile all drivers into both apps, and let the user manually select one persisted lidar model at runtime, with Hesai P128 as the default.

**Architecture:** Introduce a platform-neutral C++17 driver contract and registry, characterize both existing P128 implementations with common fixtures, then replace them with one shared P128 driver. Mac keeps pybind11/PyQt and iOS keeps Objective-C++/Swift/Metal; only protocol parsing, calibration, frame assembly, schemas, and driver metadata move into `core/`.

**Tech Stack:** C++17, pybind11, Python 3.11+, UV, unittest, Objective-C++, Swift 6, SwiftUI, Metal, XCTest, XCUITest, XcodeGen.

## Global Constraints

- Compile every supported lidar driver into both applications; do not implement downloadable plugins or build-time model variants.
- Support one active lidar at a time and require manual model selection; do not implement automatic detection.
- Default a fresh install to driver ID `hesai-p128` and persist later selections.
- Require only `x`, `y`, and `z`; every other point field is optional.
- `Active Field = None` uses fixed point color and disables Color Map.
- Remove `Solid` from Color Map; selecting a scalar field restores the last real Color Map, defaulting to `Turbo`.
- A missing selected field falls back to Active Field `None`.
- Keep sockets, threads, pybind11, Objective-C++, Swift, Qt, Metal, and application lifecycle outside `core/`.
- Preserve existing P128 output until golden fixture tests define intentional differences.

---

### Task 1: Shared C++17 Driver Contract And Registry

**Files:**
- Create: `core/include/lidar/field_schema.hpp`
- Create: `core/include/lidar/lidar_types.hpp`
- Create: `core/include/lidar/lidar_driver.hpp`
- Create: `core/include/lidar/driver_registry.hpp`
- Create: `core/src/driver_registry.cpp`
- Create: `core/tests/driver_registry_tests.cpp`

**Interfaces:**
- Produces: `lidar::DriverId`, `FieldId`, `FieldDescriptor`, `PointFrame`, `UdpDatagram`, `ParseStatus`, `ParseResult`, `DriverInfo`, `LidarDriver`, and `DriverRegistry`.
- `DriverRegistry::create(std::string_view id)` returns `std::unique_ptr<LidarDriver>` or `nullptr` for an unknown ID.

- [ ] **Step 1: Write the failing registry test**

Create a synthetic driver in `core/tests/driver_registry_tests.cpp` and assert:

```cpp
assert(registry.list().size() == 1);
assert(registry.list().front().id == "synthetic");
assert(registry.create("synthetic") != nullptr);
assert(registry.create("missing") == nullptr);
assert(!registry.registerDriver(info, factory));
```

- [ ] **Step 2: Verify the test fails before the contract exists**

Run:

```bash
clang++ -std=c++17 -Icore/include \
  core/tests/driver_registry_tests.cpp core/src/driver_registry.cpp \
  -o /tmp/lidar-driver-registry-tests
```

Expected: compilation fails because the headers and registry implementation do not exist.

- [ ] **Step 3: Implement the minimal C++17 contract**

Use stable string IDs and schema-driven optional scalar fields:

```cpp
namespace lidar {
using DriverId = std::string;

enum class FieldId { X, Y, Z, Intensity, Timestamp, Ring, ReturnType, Distance, Azimuth, Elevation };
enum class ParseStatus { NeedMoreData, FrameReady, PacketMismatch, MalformedPacket };

struct FieldDescriptor {
    FieldId id;
    std::string name;
    bool colorMappable;
};

struct PointFrame {
    std::vector<float> x;
    std::vector<float> y;
    std::vector<float> z;
    std::unordered_map<FieldId, std::vector<float>> optionalScalars;
};

struct UdpDatagram {
    const std::uint8_t* payload;
    std::size_t size;
    double receiveTimestampSeconds;
};
}
```

Require `PointFrame::valid()` to verify equal XYZ lengths and optional field lengths.

- [ ] **Step 4: Compile and run the registry test**

```bash
clang++ -std=c++17 -Wall -Wextra -Wpedantic -Icore/include \
  core/tests/driver_registry_tests.cpp core/src/driver_registry.cpp \
  -o /tmp/lidar-driver-registry-tests && /tmp/lidar-driver-registry-tests
```

Expected: exit code `0`, with no warnings.

- [ ] **Step 5: Commit**

```bash
git add core
git commit -m "feat: add shared lidar driver contract"
```

---

### Task 2: Golden P128 Packet And Scan Characterization

**Files:**
- Create: `testdata/p128/README.md`
- Create: `core/tests/p128_fixture.hpp`
- Create: `core/tests/p128_expected.hpp`
- Create: `apps/macos/tests/test_p128_golden.py`
- Create: `apps/ios/HesaiViewerTests/P128GoldenTests.mm`
- Modify: `apps/ios/HesaiViewer.xcodeproj/project.pbxproj`
- Modify: `apps/ios/project.yml`

**Interfaces:**
- Produces deterministic protocol-1.4 packets with `EE FF`, version `1.4`, 128 channels, two blocks, sequence flag, and configurable sequence/azimuth/distance/intensity.
- Produces expected packet acceptance, scan boundaries, point counts, and normalized point samples consumed by Task 3.

- [ ] **Step 1: Add a deterministic fixture builder**

Implement:

```cpp
std::vector<std::uint8_t> makeP128Packet(
    std::uint32_t sequence,
    std::uint16_t firstAzimuth,
    std::uint16_t secondAzimuth,
    std::uint16_t rawDistance = 1000,
    std::uint8_t intensity = 42
);
```

Generate packet sequences that cover normal progression, azimuth wrap, duplicate sequence, one-packet gap, small out-of-order sequence, and large backward restart.

- [ ] **Step 2: Write characterization tests against both existing implementations**

Assert each implementation's current behavior explicitly. Where behavior differs, record both expectations in `p128_expected.hpp` rather than forcing equality. Normalize timestamps to `timestamp - frameFirstTimestamp` before comparison.

- [ ] **Step 3: Run Mac characterization**

```bash
cd apps/macos
uv run python -m unittest tests.test_p128_golden -v
```

Expected: PASS and a stable expected frame/point summary.

- [ ] **Step 4: Run iOS characterization**

```bash
cd apps/ios
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,id=5D5ED413-C7B4-4F33-8A67-DAC9DB6C4399' \
  -only-testing:HesaiViewerTests/P128GoldenTests
```

Expected: PASS with the documented iOS restart behavior.

- [ ] **Step 5: Commit**

```bash
git add testdata core/tests apps/macos/tests apps/ios
git commit -m "test: characterize p128 decoding across platforms"
```

---

### Task 3: Shared Hesai P128 Driver

**Files:**
- Create: `core/include/lidar/hesai/p128_driver.hpp`
- Create: `core/src/hesai/p128_driver.cpp`
- Create: `core/src/hesai/p128_calibration.cpp`
- Create: `core/tests/p128_driver_tests.cpp`
- Modify: `core/src/driver_registry.cpp`
- Reference: `apps/macos/native/p128_native.cpp`
- Reference: `apps/macos/native/hesai_p128.cpp`
- Reference: `apps/ios/HesaiViewer/Core/P128Parser.cpp`
- Reference: `apps/ios/HesaiViewer/Core/P128Converter.cpp`
- Reference: `apps/ios/HesaiViewer/Core/FrameAssembler.cpp`

**Interfaces:**
- Produces registered driver ID `hesai-p128`.
- `P128Driver::parse(UdpDatagram)` returns the shared `ParseResult` and `PointFrame` schema.

- [ ] **Step 1: Write failing shared-driver tests from Task 2 fixtures**

Test packet mismatch, malformed length, initial partial scan suppression, complete scan publication, distance code `<75` filtering, sequence gap invalidation, duplicate suppression, small out-of-order suppression, and large backward restart.

- [ ] **Step 2: Verify tests fail because `P128Driver` does not exist**

```bash
clang++ -std=c++17 -Wall -Wextra -Wpedantic -Icore/include -Icore/tests \
  core/tests/p128_driver_tests.cpp core/src/driver_registry.cpp \
  core/src/hesai/p128_driver.cpp core/src/hesai/p128_calibration.cpp \
  -o /tmp/p128-driver-tests
```

Expected: compilation failure for missing P128 implementation.

- [ ] **Step 3: Port protocol parsing, calibration, conversion, and frame assembly**

Use the iOS large-backward-jump restart rule as the target shared behavior because it recovers from sensor reboot. Preserve Mac optional metadata fields through `optionalScalars`. Return `PacketMismatch` for a non-P128 header/layout and `MalformedPacket` after the protocol family matches but structural validation fails.

- [ ] **Step 4: Run shared P128 tests**

```bash
clang++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Icore/include -Icore/tests \
  core/tests/p128_driver_tests.cpp core/src/driver_registry.cpp \
  core/src/hesai/p128_driver.cpp core/src/hesai/p128_calibration.cpp \
  -o /tmp/p128-driver-tests && /tmp/p128-driver-tests
```

Expected: all fixture cases pass with no compiler warnings.

- [ ] **Step 5: Commit**

```bash
git add core
git commit -m "feat: add shared hesai p128 driver"
```

---

### Task 4: Mac Driver Selection And Shared-Core Binding

**Files:**
- Create: `apps/macos/native/lidar_pybind.cpp`
- Modify: `apps/macos/setup.py`
- Modify: `apps/macos/hesai_viewer/native_udp.py`
- Modify: `apps/macos/hesai_viewer/cli.py`
- Modify: `apps/macos/hesai_viewer/viewer.py`
- Create: `apps/macos/tests/test_driver_selection.py`
- Modify: `apps/macos/tests/test_native_p128.py`
- Delete after parity passes: `apps/macos/native/p128_native.cpp`
- Delete after parity passes: `apps/macos/native/hesai_p128.cpp`
- Delete after parity passes: `apps/macos/native/hesai_p128.h`

**Interfaces:**
- Consumes: `DriverRegistry`, driver ID `hesai-p128`, `PointFrame`, and field schemas.
- Produces Python APIs `available_drivers()`, `Receiver(port, driver_id)`, `Receiver.fields()`, and `Receiver.latest_frame()`.

- [ ] **Step 1: Write failing Python selection tests**

Assert:

```python
self.assertIn("hesai-p128", available_drivers())
self.assertEqual(resolve_driver_id(None, {}), "hesai-p128")
self.assertEqual(resolve_driver_id(None, {"lidar_driver": "hesai-p128"}), "hesai-p128")
with self.assertRaises(ValueError):
    Receiver(7505, "missing")
```

- [ ] **Step 2: Add `--lidar` and persisted selection**

Define:

```python
parser.add_argument("--lidar", choices=available_drivers(), default=None)
```

Command-line selection overrides persisted selection; otherwise use persisted selection, then `hesai-p128`.

- [ ] **Step 3: Replace the monolithic P128 binding with the shared core**

Update `setup.py` sources to compile `lidar_pybind.cpp`, `../../../core/src/driver_registry.cpp`, and shared driver sources. Keep pybind11 as a build-only dependency.

- [ ] **Step 4: Run Mac tests**

```bash
cd apps/macos
uv sync
uv run python -m unittest discover -s tests -v
```

Expected: all existing 37 tests plus selection and golden tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/macos
git commit -m "feat: select shared lidar drivers on macos"
```

---

### Task 5: iOS Driver Selection And Shared-Core Bridge

**Files:**
- Modify: `apps/ios/HesaiViewer/Bridge/P128Bridge.h`
- Modify: `apps/ios/HesaiViewer/Bridge/P128Bridge.mm`
- Rename: bridge types from P128-specific names to `LidarBridge` where externally visible
- Modify: `apps/ios/HesaiViewer/ViewerModels.swift`
- Modify: `apps/ios/HesaiViewer/ViewerViewModel.swift`
- Modify: `apps/ios/HesaiViewer/ViewerSettingsView.swift`
- Modify: `apps/ios/project.yml`
- Modify: `apps/ios/HesaiViewer.xcodeproj/project.pbxproj`
- Create: `apps/ios/HesaiViewerTests/LidarDriverSelectionTests.swift`
- Delete after parity passes: `apps/ios/HesaiViewer/Core/P128Parser.*`
- Delete after parity passes: `apps/ios/HesaiViewer/Core/P128Converter.*`
- Delete after parity passes: `apps/ios/HesaiViewer/Core/FrameAssembler.*`

**Interfaces:**
- Consumes: shared registry and `hesai-p128` driver.
- Produces Swift `LidarDriverDescriptor`, persisted `selectedDriverID`, available field schema, and immutable render frames.

- [ ] **Step 1: Write failing Swift tests**

Test that fresh settings choose `hesai-p128`, saved IDs restore, invalid IDs fall back to `hesai-p128`, switching calls stop/reset/start once, stale frame clears, and camera state remains unchanged.

- [ ] **Step 2: Expose registry and driver selection through Objective-C++**

Bridge methods:

```objc
+ (NSArray<LidarDriverDescriptor *> *)availableDrivers;
- (instancetype)initWithPort:(uint16_t)port driverID:(NSString *)driverID;
- (NSArray<LidarFieldDescriptor *> *)availableFields;
```

- [ ] **Step 3: Add `Lidar Model` at the top of Settings**

Use a `Picker` backed by registry descriptors. Persist the stable driver ID, not the display name. Do not include Auto Detect.

- [ ] **Step 4: Compile shared C++ sources in XcodeGen and the checked-in project**

Add `../../../core/include` to header search paths and shared `.cpp` files to sources. Regenerate the project and verify the checked-in `project.pbxproj` matches.

- [ ] **Step 5: Run iOS tests**

```bash
cd apps/ios
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,id=5D5ED413-C7B4-4F33-8A67-DAC9DB6C4399'
```

Expected: all unit and UI tests pass, including manual model selection persistence.

- [ ] **Step 6: Commit**

```bash
git add core apps/ios
git commit -m "feat: select shared lidar drivers on ios"
```

---

### Task 6: Schema-Driven Active Field And Color Map

**Files:**
- Modify: `apps/macos/hesai_viewer/point_cloud.py`
- Modify: `apps/macos/hesai_viewer/viewer.py`
- Modify: `apps/macos/tests/test_viewer_metrics.py`
- Modify: `apps/ios/HesaiViewer/PointCloudConfiguration.swift`
- Modify: `apps/ios/HesaiViewer/PointCloudFrame.swift`
- Modify: `apps/ios/HesaiViewer/ViewerSettingsView.swift`
- Modify: `apps/ios/HesaiViewer/Metal/PointCloudShaders.metal`
- Modify: `apps/ios/HesaiViewerTests/SettingsPreviewSessionTests.swift`
- Modify: `apps/ios/HesaiViewerUITests/HesaiViewerUITests.swift`

**Interfaces:**
- Consumes each frame's mandatory XYZ and optional field schema.
- Produces Active Field menu `None`, `X`, `Y`, `Z`, plus available color-mappable optional fields.

- [ ] **Step 1: Add failing cross-platform behavior tests**

Cover XYZ-only frame rendering, Active Field `None`, Solid removal, Color Map disabled for None, default Turbo on first field selection, retained last map, and fallback to None when a driver lacks the selected field.

- [ ] **Step 2: Separate fixed-color rendering from Color Map enums**

Remove `solid` from stored Color Map values. Migrate legacy persisted `solid` to Active Field `None` plus default `turbo` map.

- [ ] **Step 3: Make field menus schema-driven**

Never inspect dtype names or fixed Swift enums to infer availability. Build menu choices from the driver/frame schema and prepend `None`, `X`, `Y`, `Z`.

- [ ] **Step 4: Run focused UI and model tests, then full suites**

```bash
cd apps/macos && uv run python -m unittest discover -s tests -v
cd ../../apps/ios && xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,id=5D5ED413-C7B4-4F33-8A67-DAC9DB6C4399'
```

Expected: all tests pass and no UI test needs multiple taps to change a field or map.

- [ ] **Step 5: Commit**

```bash
git add apps/macos apps/ios
git commit -m "refactor: drive point coloring from field schemas"
```

---

### Task 7: Full Validation And Documentation

**Files:**
- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-07-12-multi-lidar-driver-design.md` only if implementation intentionally differs

- [ ] **Step 1: Run shared C++ tests**

Run the strict C++17 registry and P128 test commands from Tasks 1 and 3. Expected: no warnings and exit code `0`.

- [ ] **Step 2: Run Mac and tool suites**

```bash
cd apps/macos
uv sync
uv run python -m unittest discover -s tests -v
cd ../..
python3 -m unittest discover -s tools/pcap_tools -p 'test_*.py'
clang++ -std=c++17 -O2 -Wall -Wextra -Wpedantic \
  tools/udp_forwarder/forward_udp.cpp -o /tmp/lidar-forward-udp
```

Expected: all tests pass and the relay compiles without warnings.

- [ ] **Step 3: Run complete iOS validation**

```bash
cd apps/ios
xcodebuild test -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'platform=iOS Simulator,id=5D5ED413-C7B4-4F33-8A67-DAC9DB6C4399'
xcodebuild analyze -project HesaiViewer.xcodeproj -scheme HesaiViewer \
  -destination 'generic/platform=iOS Simulator'
```

Expected: unit tests, UI tests, build, and static analysis succeed.

- [ ] **Step 4: Update README commands and architecture**

Document manual `Lidar Model` selection, `--lidar hesai-p128`, required XYZ fields, optional schema fields, and Active Field/Color Map behavior.

- [ ] **Step 5: Review and commit**

```bash
git diff --check
git status --short
git add README.md docs core apps tools testdata
git commit -m "docs: describe runtime lidar driver selection"
```
