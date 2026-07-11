# Live PCD Dump and Selection Design

## Goal

Preserve useful per-point sensor fields throughout the live pipeline, allow one-frame binary PCD dumps without blocking reception or rendering, and provide explicit pause/resume plus paused-frame region inspection.

## Point Schema

Each parsed point will contain nine fields:

- `x`, `y`, `z`: calibrated Cartesian coordinates in meters (`float32`);
- `intensity`: return intensity (`uint8`);
- `timestamp`: packet receive timestamp in seconds (`float64`);
- `ring`: zero-based laser channel index from 0 through 127 (`uint16`);
- `distance`: measured distance in meters after applying the protocol distance unit (`float32`);
- `azimuth`: calibrated, firing-time- and motor-speed-compensated azimuth in degrees (`float32`);
- `elevation`: calibrated elevation in degrees (`float32`).

The native converter will retain the four additional fields when it computes XYZ. The Python structured array carries all nine fields. Rendering continues to upload only XYZ and computed color data to the GPU.

Packet-level values such as sequence, motor speed, return mode, CRC, functional-safety data, IMU bytes, signatures, and complete UDP payloads will not be duplicated into every point. Lossless packet recording is outside this feature's scope.

## Keyboard and Selection Interaction

- `Space` toggles the live display timer between playing and paused.
- While paused, right-button drag draws a rectangular selection. Left-button camera interaction remains unchanged.
- While playing, right-button drag retains the existing camera behavior and does not select points.
- Releasing a valid selection opens a non-modal table containing every selected point and all nine structured-array fields.
- Empty selections do not open a table.

The existing screen-projection selection and point-inspection window will be reused. The pause shortcut supplies the stable-frame precondition already enforced by selection handling.

## One-Frame PCD Dump

- `D` snapshots the current complete, unfiltered point-cloud frame.
- Dumps do not use `visible_points`; viewer filters and `max_points` therefore do not alter saved data.
- The snapshot is copied before background work starts so later live-frame replacement cannot mutate the saved frame.
- A single background worker writes a PCD file with `DATA binary` and all nine fields.
- If a dump is already running, another `D` press is rejected with a `dump busy` status instead of queueing another frame.
- An empty or unavailable current frame produces a status message and no file.

At viewer startup, the output root is captured as:

```python
Path.cwd() / "pcd_dumps"
```

This means the directory is created under the location from which the user launches `hesai-viewer`, not under the source package. It is created lazily on the first successful dump. File names use local wall-clock time with millisecond precision:

```text
hesai_YYYYMMDD_HHMMSS_mmm.pcd
```

Exclusive file creation or an equivalent collision-safe suffix prevents overwriting an existing dump.

## Status and Error Handling

Dump state is reported through a short status line in the existing top-right information label:

- saving: `Dumping <filename>...`;
- success: `Saved <filename>`;
- occupied worker: `Dump busy`;
- no frame: `No point cloud to dump`;
- failure: `Dump failed: <reason>`.

The normal FPS/statistics refresh must retain the active dump status instead of immediately erasing it. Completion is marshalled back to the Qt GUI thread before widgets are updated. Errors never stop UDP reception or close the viewer.

## Lifecycle

The viewer owns one background executor. Window shutdown prevents new dumps and shuts down the executor without blocking indefinitely on unrelated work. A dump already writing its copied snapshot may finish safely.

## Validation

Automated tests will cover:

- native parsing preserves `ring`, metric `distance`, compensated `azimuth`, and calibrated `elevation` along with the existing fields;
- binary PCD header field/type declarations match the structured payload and round-trip through the repository PCD reader;
- dump output uses the startup working directory and unfiltered current frame;
- an in-progress dump rejects an additional request;
- dump errors are reported without raising through the GUI event loop;
- `Space` toggles the timer and leaves a stable frame available for selection;
- paused selection exposes all nine fields;
- existing selection, rendering, receiver, and parser tests continue to pass.
