# Viewer Keyboard Shortcuts Design

## Goal

Add window-level keyboard shortcuts for adjusting point size, resetting the camera, and hiding or restoring all informational overlays without changing the persisted point-cloud configuration format.

## Shortcuts

- `+` and `=` increase the point size by `0.5`. Supporting `=` makes the shortcut work naturally on keyboards where `+` requires Shift.
- `-` decreases the point size by `0.5`, clamped to a minimum of `0.5`.
- `R` resets the 3D view to the application's existing default camera view.
- `I` toggles all informational overlays together, including the top-right information display and the bottom-right color legend.

Shortcuts use window scope so they remain active when either the main window or the point-cloud view has focus. Letter shortcuts are case-insensitive through Qt's standard key-sequence handling.

## State and Behavior

Point-size changes update the in-memory runtime configuration and the current viewer options, then immediately rerender the current frame. They do not write configuration files.

The information toggle keeps a single boolean visibility state. When information is disabled, both the top-right information display and color legend remain hidden even when frame or FPS updates occur. When information is enabled again, the top-right display is restored and the color legend is recomputed from the current frame. The legend still honors its normal eligibility rules: it remains hidden for solid coloring, missing fields, or invalid numeric ranges.

Camera reset delegates to the viewer's existing/default camera setup rather than introducing a second set of camera constants.

## Implementation Shape

Register the shortcuts alongside the existing window-level shortcuts. Each shortcut delegates to a small method with one responsibility:

- adjust and apply point size;
- restore the default camera state;
- toggle informational overlays.

Overlay update methods must consult the information-visibility state so timer-driven or frame-driven refreshes cannot accidentally show hidden UI.

## Validation

Automated tests will verify:

- both `+`/`=` and `-` use a `0.5` step;
- point size never drops below `0.5`;
- the current frame is rerendered after a size change;
- reset restores the default camera state;
- `I` hides both information regions and restores eligible regions;
- normal refreshes do not reveal overlays while information is disabled.

Run the existing test suite after the focused shortcut tests.
