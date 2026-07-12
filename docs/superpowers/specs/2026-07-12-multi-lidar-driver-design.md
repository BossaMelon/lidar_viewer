# Multi-Lidar Driver Architecture Design

## Goal

Turn the product into a vendor-neutral **Lidar Viewer** that ships all supported lidar decoders in one application. The user manually selects one lidar model at runtime. The first and default model is Hesai P128 / Pandar128E3X.

This design supports one active lidar at a time. It does not include automatic model detection, simultaneous multi-lidar reception, fusion, extrinsic calibration, or dynamically downloaded plugins.

## Product Behavior

Settings exposes `Lidar Model` at the top. The menu lists every driver compiled into the application. There is no `Auto Detect` item.

- A fresh install selects `Hesai P128`.
- The selected model is persisted and restored at launch.
- Only the selected driver receives packets.
- Switching models stops reception, clears the incomplete scan and stale point frame, resets the new driver, and restarts reception.
- Switching models preserves the camera pose and viewer interaction state.
- A packet rejected by the selected driver reports `Packet format mismatch`; it never causes an automatic driver switch.

## Repository Structure

```text
lidar_viewer/
├── core/
│   ├── include/lidar/
│   │   ├── lidar_driver.hpp
│   │   ├── lidar_types.hpp
│   │   ├── field_schema.hpp
│   │   └── driver_registry.hpp
│   ├── src/
│   │   ├── driver_registry.cpp
│   │   └── hesai/p128/
│   └── tests/
├── apps/
│   ├── macos/
│   │   ├── pybind/
│   │   ├── hesai_viewer/
│   │   └── tests/
│   └── ios/
│       ├── HesaiViewer/
│       ├── Bridge/
│       └── HesaiViewerTests/
└── tools/
```

The shared core is standard C++17 and has no Python, NumPy, pybind11, Objective-C, Swift, Metal, Qt, Apple framework, or socket-lifecycle dependency.

## Driver Contract

The registry owns built-in driver factories. Drivers are linked statically into both applications.

```cpp
using DriverId = std::string_view;

struct DriverInfo {
    DriverId id;
    std::string_view vendor;
    std::string_view model;
    const std::vector<FieldDescriptor>& fields;
};

class LidarDriver {
public:
    virtual ~LidarDriver() = default;
    virtual const DriverInfo& info() const noexcept = 0;
    virtual void reset() = 0;
    virtual ParseResult parse(const UdpDatagram& datagram) = 0;
};
```

`parse()` accepts one UDP payload plus receive metadata and returns one of:

- `NeedMoreData`: valid packet consumed, no complete scan yet.
- `FrameReady`: one complete point frame is available.
- `PacketMismatch`: packet does not match the manually selected model.
- `MalformedPacket`: model matches but packet contents are invalid.

The driver owns protocol parsing, calibration, point conversion, sequence handling, and scan assembly. Platform receivers own sockets, receive threads, buffering, and application lifecycle.

## Point Cloud Contract

The only mandatory fields are:

```text
x: float32
y: float32
z: float32
```

Every other field is optional, including:

```text
intensity, timestamp, ring, return_type, distance, azimuth, elevation
```

Each frame carries a schema describing available fields. Optional fields use typed contiguous arrays or interleaved storage described by the schema; the renderer must not assume that intensity or timestamp exists.

The shared representation should preserve a neutral, sufficiently rich form. Platform adapters may create optimized views:

- Mac adapter exposes NumPy arrays through pybind11.
- iOS adapter creates the compact Metal vertex buffer required by the renderer.

## Active Field And Color Mapping

`Active Field` and `Color Map` are separate concepts.

- `Active Field = None` uses the fixed point color.
- `Solid` is removed from the Color Map menu.
- Color Map is disabled or hidden while Active Field is `None`.
- Selecting `X`, `Y`, `Z`, or an available optional scalar field enables Color Map.
- The Color Map menu contains only real mappings such as Gray, Jet, Turbo, Viridis, Plasma, Inferno, Hot, Cool, and Red/Blue.
- The last non-solid Color Map is retained while Active Field is `None` and restored when a field is selected.
- If a driver switch removes the selected field, Active Field becomes `None` and rendering returns to the fixed point color.

The field menu always contains `None`, `X`, `Y`, and `Z`, plus compatible scalar fields advertised by the selected driver.

## Platform Integration

### macOS

pybind11 remains a build-time dependency. The binding wraps the shared registry, selected driver, frames, schemas, and statistics. Python/PyQt owns settings persistence and UI presentation.

The existing console command remains available. A new option allows deterministic selection:

```text
lidar-viewer --lidar hesai-p128 --port 7505
```

The persisted GUI selection is used when the command line does not override it.

### iOS

Objective-C++ owns C++ registry and driver instances. Swift sees immutable model descriptors, field descriptors, point frames, and parse status. Swift persists the selected driver ID using app settings.

The app continues using Metal for rendering. The bridge converts only fields required for current rendering and selected color mapping.

## P128 Migration

The two current P128 implementations must not be collapsed by choosing one arbitrarily. They differ in timestamp representation, output fields, and sequence-restart handling.

Before extraction, add golden fixture tests that feed identical packet sequences through both implementations and compare:

- accepted and rejected packets;
- sequence-gap, duplicate, out-of-order, and restart behavior;
- frame boundaries and block counts;
- point counts and intensity;
- XYZ within an explicit tolerance;
- ring, distance, azimuth, and elevation when available;
- timestamp after normalization to frame-relative offsets.

After the expected behavior is documented, implement one shared P128 driver and keep platform-only output adaptation outside the core.

## Error Handling And Status

The viewer exposes concise operational states:

```text
Stopped
Waiting for data
Receiving
Packet format mismatch
Malformed packet
```

Repeated mismatch errors are rate-limited in the UI and counters. A mismatch never changes the selected driver. A malformed packet invalidates the affected incomplete scan according to that driver's policy.

## Testing

Required coverage:

- Registry contains every compiled driver and rejects duplicate IDs.
- Fresh settings default to `hesai-p128`.
- Driver selection persists across launches.
- Switching drivers resets receiver and incomplete scan without resetting camera state.
- Mandatory XYZ-only frames render correctly.
- Optional field menus follow the frame schema.
- Missing selected fields fall back to Active Field `None`.
- Active Field `None` uses fixed color and disables Color Map.
- Golden P128 packet and scan differential tests pass on host C++.
- Existing Mac, iOS, PCAP, UDP forwarding, rendering, and UI tests remain green.

## Delivery Sequence

1. Introduce shared types, registry, and a test-only synthetic driver without changing P128 behavior.
2. Refactor Mac and iOS application state to select drivers and consume schemas.
3. Apply the Active Field and Color Map behavior changes.
4. Add golden P128 differential fixtures.
5. Move P128 protocol logic into the shared core.
6. Remove duplicate P128 implementations only after both platform suites pass against the shared driver.
