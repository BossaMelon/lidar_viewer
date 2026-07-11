# Viewer Keyboard Shortcuts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add window-scoped shortcuts for point-size adjustment, camera reset, and unified information-overlay visibility.

**Architecture:** Keep shortcut registration in `LiveViewer._init_shortcuts` and delegate behavior to three focused methods. Store overlay visibility as runtime-only viewer state, and make normal label/legend refresh paths respect it so hidden overlays stay hidden.

**Tech Stack:** Python 3.11, PyQt5 `QShortcut`, pyqtgraph OpenGL view, `unittest`, NumPy.

## Global Constraints

- Point-size changes use an exact `0.5` step and clamp at `0.5`.
- `+` and `=` both increase point size; `-` decreases it.
- `R` restores the existing default camera position: distance `100`, elevation `70`, azimuth `-90`.
- `I` controls both the top-right status label and bottom-right color legend.
- No shortcut writes persistent configuration.
- The color legend still follows its existing field, color-mode, finite-range, and valid-range conditions.
- The source directory is not a Git repository, so commit steps are intentionally omitted.

---

### Task 1: Point-size shortcuts

**Files:**
- Modify: `hesai_viewer/viewer.py:225-241, 480-532`
- Test: `tests/test_viewer_metrics.py`

**Interfaces:**
- Consumes: `LiveViewer.pointcloud_config`, `LiveViewer.options`, `LiveViewer._apply_config(config)`.
- Produces: `LiveViewer._adjust_point_size(delta: float) -> None` and window shortcuts `+`, `=`, `-`.

- [ ] **Step 1: Write failing point-size behavior tests**

Add tests that construct a lightweight fake viewer with `pointcloud_config`, frozen `ViewerOptions`, and a recording `_apply_config`. Invoke `LiveViewer._adjust_point_size(fake, 0.5)` and assert the applied `pointcloud_only.size` is increased by `0.5`; invoke with `-0.5` at sizes `1.0` and `0.5` and assert results `0.5` and `0.5`.

- [ ] **Step 2: Run tests and verify failure**

Run: `uv run python -m unittest tests.test_viewer_metrics.RollingFrameRateTest.test_point_size_shortcut_uses_half_point_steps tests.test_viewer_metrics.RollingFrameRateTest.test_point_size_shortcut_clamps_at_half_point -v`

Expected: both tests fail because `LiveViewer._adjust_point_size` does not exist.

- [ ] **Step 3: Implement point-size adjustment and register shortcuts**

Add:

```python
def _adjust_point_size(self, delta: float) -> None:
    point_size = max(0.5, float(self.pointcloud_config["size"]) + delta)
    self._apply_config({"pointcloud_only": {**self.pointcloud_config, "size": point_size}})
```

Extend `_init_shortcuts` with `+`, `=`, and `-`, using lambdas that call `_adjust_point_size(0.5)` or `_adjust_point_size(-0.5)`. Keep `Qt.WindowShortcut` and retain each `QShortcut` in `self.shortcuts`.

- [ ] **Step 4: Run focused tests**

Run: `uv run python -m unittest tests.test_viewer_metrics.RollingFrameRateTest.test_point_size_shortcut_uses_half_point_steps tests.test_viewer_metrics.RollingFrameRateTest.test_point_size_shortcut_clamps_at_half_point -v`

Expected: 2 tests pass.

### Task 2: Camera reset shortcut

**Files:**
- Modify: `hesai_viewer/viewer.py:213-241`
- Test: `tests/test_viewer_metrics.py`

**Interfaces:**
- Consumes: `LiveViewer.gl_view.setCameraPosition(...)`.
- Produces: `LiveViewer._reset_view() -> None` and window shortcut `r`.

- [ ] **Step 1: Write the failing camera-reset test**

Create a fake GL view that records keyword arguments passed to `setCameraPosition`. Call `LiveViewer._reset_view(fake)` and assert the final call is `{"distance": 100, "elevation": 70, "azimuth": -90}`.

- [ ] **Step 2: Run the test and verify failure**

Run: `uv run python -m unittest tests.test_viewer_metrics.RollingFrameRateTest.test_reset_view_restores_default_camera -v`

Expected: failure because `_reset_view` does not exist.

- [ ] **Step 3: Implement reset and register `r`**

Add:

```python
def _reset_view(self) -> None:
    self.gl_view.setCameraPosition(distance=100, elevation=70, azimuth=-90)
```

Register `("r", self._reset_view)` in `_init_shortcuts` with window scope.

- [ ] **Step 4: Run the focused test**

Run: `uv run python -m unittest tests.test_viewer_metrics.RollingFrameRateTest.test_reset_view_restores_default_camera -v`

Expected: 1 test passes.

### Task 3: Unified information visibility

**Files:**
- Modify: `hesai_viewer/viewer.py:188-267, 566-616`
- Test: `tests/test_viewer_metrics.py`

**Interfaces:**
- Consumes: `fps_label.show/hide`, `color_legend.show/hide`, `_update_color_legend(points)`, `_render_current_frame()`.
- Produces: `LiveViewer.info_visible: bool`, `LiveViewer._toggle_info() -> None`, and window shortcut `i`.

- [ ] **Step 1: Write failing overlay tests**

Use fake label and legend objects that record `show` and `hide`. Verify `_toggle_info` changes `info_visible` from true to false and hides both widgets. Toggle again with a fake current point cloud and recording `_render_current_frame`; assert the status label is shown and rerender is requested. Add a test that calls `_set_fps_text` while hidden and confirms the label remains hidden, plus a test that calls `_update_color_legend` with eligible numeric data while hidden and confirms the legend is not shown.

- [ ] **Step 2: Run overlay tests and verify failure**

Run: `uv run python -m unittest tests.test_viewer_metrics.RollingFrameRateTest.test_info_toggle_hides_and_restores_overlays tests.test_viewer_metrics.RollingFrameRateTest.test_hidden_info_stays_hidden_during_refresh -v`

Expected: failures because `info_visible` and `_toggle_info` do not exist and refresh paths do not guard visibility.

- [ ] **Step 3: Implement runtime visibility state and refresh guards**

Initialize `self.info_visible = True` before `_init_gl_ui()`. Add:

```python
def _toggle_info(self) -> None:
    self.info_visible = not self.info_visible
    if not self.info_visible:
        self.fps_label.hide()
        self.color_legend.hide()
        return
    self.fps_label.show()
    self._render_current_frame()
```

Register `("i", self._toggle_info)` in `_init_shortcuts`. At the start of `_update_color_legend`, hide and return when `info_visible` is false. At the end of `_set_fps_text`, explicitly show the label only when `info_visible` is true and otherwise keep it hidden.

- [ ] **Step 4: Run overlay tests**

Run: `uv run python -m unittest tests.test_viewer_metrics.RollingFrameRateTest.test_info_toggle_hides_and_restores_overlays tests.test_viewer_metrics.RollingFrameRateTest.test_hidden_info_stays_hidden_during_refresh -v`

Expected: 2 tests pass.

### Task 4: Full verification

**Files:**
- Verify: `hesai_viewer/viewer.py`
- Verify: `tests/test_viewer_metrics.py`

**Interfaces:**
- Consumes: all methods and shortcuts from Tasks 1-3.
- Produces: verified shortcut feature with no known regressions.

- [ ] **Step 1: Run formatting and static checks configured by the project**

Run: `uv run ruff check hesai_viewer tests`

Expected: exit code 0.

- [ ] **Step 2: Run the complete test suite**

Run: `uv run python -m unittest discover -s tests -v`

Expected: all tests pass.

- [ ] **Step 3: Inspect the final diff**

Because no Git metadata exists, inspect modified sections directly with:

`sed -n '188,660p' hesai_viewer/viewer.py && sed -n '1,220p' tests/test_viewer_metrics.py`

Expected: only shortcut behavior, overlay guards, and their focused tests differ from the pre-change implementation.
