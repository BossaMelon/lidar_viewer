# iOS Screen-Plane Pan Design

## Scope

Add touch translation to the iOS live P128 viewer without changing its Live-only product scope or adding point selection and filtering.

The gesture map is:

- one-finger drag: orbit;
- two-finger drag: translate along the current screen plane;
- two-finger pinch: zoom;
- two-finger drag and pinch may operate simultaneously.

Camera state remains stable when new point-cloud frames arrive. Backgrounding clears stale point data but does not reset the user's camera pose.

## Camera Model

`CameraState` gains a world-space focus point. Orbit and zoom continue to control yaw, pitch, and distance around that focus point.

Two-finger screen displacement is converted to world-space displacement using the camera's current right and up vectors. Translation scale is proportional to camera distance and vertical field of view, so the same finger motion moves approximately the same fraction of the visible scene at every zoom level. Dragging right moves the rendered point cloud right; dragging up moves it up.

The view matrix applies camera rotation, camera distance, and the negative focus-point translation. No frame-loading path changes camera state.

## Gesture Handling

`MetalPointCloudView.Coordinator` owns separate recognizers:

- a one-touch `UIPanGestureRecognizer` for orbit;
- a two-touch `UIPanGestureRecognizer` for translation;
- a `UIPinchGestureRecognizer` for zoom.

The coordinator implements `UIGestureRecognizerDelegate`. Orbit cannot recognize with the two-finger gestures because its maximum touch count is one. Translation and pinch are explicitly allowed to recognize together.

Each pan recognizer consumes incremental translation and resets its recognizer translation to zero after applying it. This avoids accumulated-delta jumps when the number of touches changes.

## Validation

Unit tests verify:

- a horizontal drag changes only the focus point in the camera screen-right direction;
- a vertical drag changes it in the camera screen-up direction;
- translation magnitude scales with camera distance;
- orbit and zoom do not erase translation;
- clearing or replacing point buffers does not reset camera state;
- gesture recognizers have the required touch counts and simultaneous-recognition policy.

Simulator UI tests continue to verify the Live-only settings surface. A physical-device test uses recorded P128 UDP replay and confirms one-finger orbit, two-finger translation, pinch zoom, combined translate/zoom, and camera stability while frames update.
