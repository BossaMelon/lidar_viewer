# Live PCD Dump and Selection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Preserve nine useful point fields, dump one complete frame asynchronously with `D`, toggle playback with Space, and inspect all fields through paused right-drag selection.

**Architecture:** Extend the native point contract at the conversion site so every downstream frame carries the fields without a second reconstruction pass. Add a focused binary PCD writer, then keep dump scheduling and Qt status integration in `LiveViewer`; reuse the existing paused selection projection and table.

**Tech Stack:** C++17, pybind11 NumPy structured dtypes, Python 3.11+, PyQt5, NumPy, `concurrent.futures`, `unittest`.

## Global Constraints

- The point schema is exactly `x y z intensity timestamp ring distance azimuth elevation`.
- `ring` is zero-based; distance is meters; azimuth is compensated degrees; elevation is calibrated degrees.
- Dumps use the unfiltered `current_point_cloud.points` snapshot and PCD `DATA binary`.
- Output root is captured at startup as `Path.cwd() / "pcd_dumps"`.
- Only one dump may run; a second request reports `Dump busy`.
- Space toggles the existing live display timer.
- Selection remains right-drag and is valid only while paused.
- The directory contains no Git metadata, so commit/worktree steps do not apply.

---

### Task 1: Preserve Native Point Fields

**Files:**
- Modify: `native/hesai_p128.h`
- Modify: `native/hesai_p128.cpp`
- Modify: `native/p128_native.cpp`
- Test: `tests/test_native_p128.py`

**Interfaces:**
- Produces native and NumPy fields `ring: uint16`, `distance: float32`, `azimuth: float32`, `elevation: float32` in addition to the existing five fields.

- [ ] Add failing assertions for the nine-field dtype and first-point values: ring `0`, distance `4.0`, azimuth about `13.257`, elevation about `14.436`.
- [ ] Run the focused parser tests and confirm failure on the five-field contract.
- [ ] Extend both C++ point structs, populate the values where calibrated XYZ is computed, copy them through `parse_packet_blocks`, and register all fields with `PYBIND11_NUMPY_DTYPE`.
- [ ] Rebuild with `uv run python setup.py build_ext --inplace` and run all native parser/receiver tests.

### Task 2: Binary PCD Writer

**Files:**
- Create: `hesai_viewer/pcd_writer.py`
- Create: `tests/test_pcd_writer.py`

**Interfaces:**
- Produces `write_binary_pcd(path: Path, points: np.ndarray) -> None`.
- Writes a packed binary payload independent of padding in the pybind11 structured dtype.

- [ ] Add a failing test that writes two nine-field points, validates `FIELDS/SIZE/TYPE/COUNT/WIDTH/POINTS/DATA`, and decodes the payload into an explicitly packed dtype.
- [ ] Run the focused test and confirm the module/function is missing.
- [ ] Implement schema validation, collision-safe parent creation by the caller, ASCII header emission, packed field copies, and binary payload writing.
- [ ] Run the focused writer test and verify exact round-trip values.

### Task 3: Space Playback and Existing Selection

**Files:**
- Modify: `hesai_viewer/viewer.py`
- Test: `tests/test_viewer_metrics.py`

**Interfaces:**
- Produces `LiveViewer._toggle_playback() -> None` and a window-scoped Space shortcut.

- [ ] Add failing fake-timer tests that verify active timers stop and inactive timers restart with `int(1000 / max(1, fps))`.
- [ ] Add a test confirming `handle_select` opens a table with the full structured selected record only while paused.
- [ ] Register `Space`, implement `_toggle_playback`, and retain the existing `timer.isActive()` selection guard.
- [ ] Run the focused playback and selection tests.

### Task 4: Asynchronous One-Frame Dump

**Files:**
- Modify: `hesai_viewer/viewer.py`
- Test: `tests/test_viewer_metrics.py`

**Interfaces:**
- Consumes `write_binary_pcd`, `current_point_cloud.points`, and the startup output root.
- Produces `_dump_current_frame()`, `_finish_dump(path, error)`, `dump_finished` Qt signal, and window-scoped `D`.

- [ ] Add failing tests for startup-directory capture, copying the unfiltered frame, busy rejection, empty-frame rejection, and status preservation in the FPS label.
- [ ] Run focused dump tests and confirm missing behavior.
- [ ] Add a one-worker executor, thread-safe completion signal, collision-safe timestamp naming, snapshot copy, status updates, and nonblocking executor shutdown from `closeEvent`.
- [ ] Run focused dump tests, including a temporary-directory real PCD write.

### Task 5: Verification

**Files:**
- Verify all modified files.

**Interfaces:**
- Produces a rebuilt native extension and verified application behavior.

- [ ] Run `uv run python setup.py build_ext --inplace`.
- [ ] Run `uv run python -m compileall -q hesai_viewer tests`.
- [ ] Run `uv run python -m unittest discover -s tests -v` and require zero failures.
- [ ] Run the native benchmark test already contained in the suite and confirm its 10,000 packets/s threshold still passes.
