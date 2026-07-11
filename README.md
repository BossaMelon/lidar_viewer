# hesai-viewer

Live Hesai P128 / Pandar128E3X UDP point cloud viewer.

## Setup

The project is managed by [uv](https://docs.astral.sh/uv/). Create the locked environment and build the C++17 extension with:

```bash
cd /Users/yuehao.wang/mb/hesai_viewer
uv sync
```

`uv sync` installs the locked Python dependencies and builds the native extension automatically. The native implementation includes P128 calibration, firing-time angle compensation, UDP validation, sequence checking, frame assembly, and XYZ conversion.

## Live Viewer

The default live command matches the current bench setup:

```bash
uv run hesai-viewer \
  --port 7505
```

Live frames contain exactly `x`, `y`, `z`, `intensity`, and `timestamp`. The timestamp is the host UDP receive time in Unix seconds. No point limit or downsampling is enabled unless `--max-points` is explicitly supplied.

The status line reports rolling display FPS, points in the latest complete frame, cumulative received packets, parse errors, and complete frames replaced before the GUI consumed them. UDP sequence gaps invalidate the affected scan instead of publishing it as complete. `UI replaced` is not a network packet-loss counter.

The viewer displays every valid return sent by the lidar. P128 distance codes below 75 are protocol status values rather than points and are discarded; code 75 is the minimum valid range of 0.3 m. The current lidar is configured to emit approximately 82.8 to 278.1 degrees; changing that physical FOV requires changing the lidar configuration.

## Diagnostics

Run the native pipeline without the GUI:

```bash
uv run python tools/benchmark_native.py --seconds 10
```

This prints packet rate, frame rate, per-frame point counts, block count, parse errors, GUI-frame replacements, and the effective socket receive buffer.

## Tests

```bash
uv run python -m unittest discover -s tests
```
