# Gain and offset controls for float gains, large offsets and several gain devices

Status: proposed. Repos: pyobs-gui (follow-up: pyobs-web-client).
Plan: `specs/plans/2026-12-14-gain-device-controls.md`.

## Problem

Verified from the code (pyobs-gui `develop` at `787f89e`, PySide6 6.12.0 in `.venv`):

- `CameraWidget`: `spinGain` and `spinGainOffset` are integer `QSpinBox`es with range 1 to 9999
  (`qt/camerawidget_ui.py`). `_do_expose()` calls `set_gain(spinGain.value())` and
  `set_offset(spinGainOffset.value())` before every exposure. Tried in `.venv`:
  `QSpinBox.setValue(16.5)` gives 16, `setValue(15680.0)` gives 9999, `setValue(0.0)` gives 1.
- So with the FLI KL4040 module (high gain default 16.5, black level 15680, maximum 16383 per
  the pyobs-flipro plan) every GUI exposure sends gain 16 and black level 9999. The module
  accepts both (`set_gain` picks the nearest table value, `set_offset` accepts any integer from 0
  to `uiBlackLevelMax`), so this is silent. With the `DummyCamera` (offset 0) every exposure sets
  the offset to 1.
- `_do_expose()` calls `set_binning()` before `set_offset()`. On the KL4040 `set_binning()` sets
  the per-mode default black level, which the GUI then overwrites with its spin box value.
- The GUI never disables or ignores the gain controls while connected: `groupGain` is only hidden
  when the module has no `IGain`, and the whole widget is disabled only until the first
  `update_gui()`.
- `VideoWidget`: `spinGain` is already a `QDoubleSpinBox` (Qt defaults: 0 to 99.99, 2 decimals,
  keyboard tracking on). `valueChanged` calls `set_gain()` on every keystroke, and
  `_on_gain_state()` calls `setValue()` without a signal blocker, so every state update that
  changes the value sends it back to the module once.
- IGain in pyobs-core 2.41.0 can describe several gains (`GainCapabilities.devices`,
  `GainState.gains`, `set_gain(gain, device=...)`), the GUI shows one.

Brief claims that turned out wrong: the video widget gain is not an integer spin box. The
`groupGain` layout with `columnstretch="2,1,2"` and the `labelGain`/`labelGainOffset` column only
exist in `qt/camerawidget.ui`, which is out of date: the committed `camerawidget_ui.py` was
generated from a 2-column version in `6a0e0cd` ("Revert camera widget to plain spin boxes, set all
values in expose()") and the `.ui` was never updated. Running `compile.sh` today would bring the
old 3-column layout back (182 changed lines in the diff).

## Decisions (proposed)

- **Only send what the user changed.** `6a0e0cd` made `expose()` send every value on purpose.
  For gain and offset that is wrong for any module that changes them itself (KL4040 per-mode black
  level). Window, binning, exposure time etc. keep the "send everything" rule.
- **"Changed" means edited by the user since the last send, not "differs from the last
  GainState".** The state can be stale: on the KL4040 `set_binning()` in the same `_do_expose()`
  changes the black level, and the new state may arrive after the comparison.
- **The `.ui` file is fixed first**, so that later `.ui` edits can be compiled with `compile.sh`.
- **Several gain devices (plan step 3) only in `CameraWidget`.** `VideoWidget` keeps device 0.
- **A combo box when `GainDevice.values` is non-empty**, a spin box otherwise (`values` defaults to
  an empty list in core, meaning no fixed list).
- **One offset control, device 0.** The core docstring allows an offset per device, the KL4040
  accepts device 0 only. A per-device offset can be added when a module needs it.

## Risks

- The KL4040 publishes `GainCapabilities` in `_on_connected()`, after the camera is connected. If
  the GUI reads the capabilities before that, it gets `None` and shows one gain row (inferred from
  the code order, not tested).
- A state update between the user's edit and the exposure overwrites the edit today (no guard in
  `_update_gain()`). Changing that is open question 4 in the plan.
