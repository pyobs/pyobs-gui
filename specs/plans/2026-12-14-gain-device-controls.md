# Plan: gain and offset controls (float gains, large offsets, several gain devices)

Status: PR A merged (pyobs-gui 2.10.2), PR B implemented (not merged). Design: `specs/2026-12-14-gain-device-controls.md`.
Repos: pyobs-gui (follow-up: pyobs-web-client).
Depends on: pyobs-core 2.41.0 (released) for step 2 only. KL4040 module: pyobs-flipro branch
`gui-kl4040` (`5b330ae`), not on `develop` yet.

Marked **verified** = read in the code or tried in `.venv`; **inferred** = not tested.

## Order and PRs

- PR A: step 1 (`.ui` sync) and step 2 (bug fix). Ships first, no new core API, no pin change.
- PR B: step 3 (several gain devices), after PR A is released. Pins `pyobs-core>=2.41.0`.
- Before starting: `.venv` has pyobs-core 2.19.0 installed, below the current pin 2.24.0
  (**verified**), so run `uv sync` first.

## 1. Bring `qt/camerawidget.ui` in line with `camerawidget_ui.py`

**Verified:** `pyside6-uic --from-imports camerawidget.ui` differs from the committed
`camerawidget_ui.py` (182 changed lines). The `.ui` still has the 3-column layout
(`columnstretch="2,1,2"`, `labelGain`, `labelGainOffset`, `labelWindow*`), the `_ui.py` is the
2-column one from `6a0e0cd`. `fitsheaderswidget.ui` also differs (not checked further, out of
scope). `pyobs_gui/qt/` is excluded from ruff; `compile.sh` in `pyobs_gui/qt/` regenerates all
`*_ui.py` files.

- [ ] Edit `camerawidget.ui` to the 2-column layout of `camerawidget_ui.py` (remove the
      `label*` value columns, `columnstretch` to match), in Designer (`designer.sh`) or by hand.
- [ ] Regenerate only `camerawidget_ui.py` (`pyside6-uic --from-imports camerawidget.ui -o
      camerawidget_ui.py`, not the whole `compile.sh`, which would touch every file because of the
      uic version line). Diff must be empty apart from the version header and import order.
- [ ] Separate commit, so the review of step 2 is not mixed with layout noise.

## 2. Fix the existing bug (PR A)

**Verified:** integer spin boxes 1 to 9999 in `CameraWidget`; gain 16.5 shown as 16, offset 15680
clamped to 9999, offset 0 shown as 1; both sent on every exposure, after `set_binning()`. No gain
test in `tests/test_camerawidget.py`. `VideoWidget.spinGain` is already a `QDoubleSpinBox`
(0 to 99.99, keyboard tracking on), sends on every `valueChanged`, and echoes state updates back.

CameraWidget:

- [ ] `.ui`: `spinGain` becomes `QDoubleSpinBox`, 2 decimals, range 0 to 1e6.
      `spinGainOffset` stays `QSpinBox`, range 0 to 2147483647 (offsets are integers in every
      module checked: KL4040, DummyCamera uses 0.0; **inferred** for other modules).
      Open: `GainState.offset` is a `float`. If a module needs a fractional offset, this becomes
      a `QDoubleSpinBox` too.
- [ ] `_gain_edited` / `_offset_edited` flags, set by `valueChanged` of the spin boxes.
      `_init_gain()` and `_update_gain()` set values inside `QtCore.QSignalBlocker`, so only the
      user sets the flags.
- [ ] `_do_expose()`: read the gain and offset values and flags at the very start, before the
      first `await` (`set_binning()` on the KL4040 publishes a new state, which may arrive during
      the awaits and overwrite the spin box; **inferred**, timing dependent). Send `set_gain` /
      `set_offset` only for edited values, then clear the flags.
- [ ] `_update_gain()` while a flag is set: see open question 4. Today it overwrites the edit.
- [ ] Docstring/comment in `_do_expose()` saying why gain and offset are the exception to "send
      every value", with a pointer to this plan.

VideoWidget:

- [ ] `spinGain`: range 0 to 1e6 (in `videowidget.ui` or in code), `setKeyboardTracking(False)`,
      so a value is sent once per finished edit, not per keystroke.
- [ ] `_on_gain_state()`: `setValue()` inside `QtCore.QSignalBlocker` (same pattern as
      `_update_controls()` in the same file), so a state update is not sent back.

Rest:

- [ ] `CHANGELOG.md` under `[Unreleased]`, "Fixed": gain with decimals, offset 0 and above 9999,
      the camera page no longer resends unchanged gain and offset before each exposure, the live
      view no longer sends the gain back on each state update.
- [ ] `pyrefly`, `ruff`, `black`, full `pytest`.

Tests (`tests/test_camerawidget.py`, `tests/test_videowidget.py`, with the existing fake comm and
proxy pattern):

- [ ] `_update_gain(GainState(gain=16.5, offset=15680))` shows 16.5 and 15680; offset 0 shows 0.
- [ ] Exposure without user edits calls neither `set_gain` nor `set_offset`.
- [ ] Edit gain only: exposure calls `set_gain(16.5)` once and no `set_offset`; second exposure
      calls nothing.
- [ ] A state update arriving during `set_binning()` (fake proxy that calls `_update_gain` from
      inside `set_binning`) does not change what is sent.
- [ ] Video: a state update does not call `set_gain`; a user edit calls it once.

Manual check (`DummyCamera`, pyobs-core):

- [ ] Camera page shows offset 0 (today 1). Take an image without touching gain: module log has
      no "Setting gain". Change gain to 12.5, expose, log shows 12.50.
- [ ] Live view (any `IVideo` module with `IGain`): typing a gain sends one `set_gain`.

Manual check (KL4040, pyobs-flipro `gui-kl4040`):

- [ ] Page shows 16.5 and 15680. Expose 1x1 and 2x2 without edits: FITS header `FLI-BLK` is
      15680 and 15800 (per-mode default), not 9999.
- [ ] Set offset 15700, expose: `FLI-BLK` 15700. Gain 3.3 is sent as typed, the state shows the
      nearest table value.

## 3. Several gain devices (PR B)

**Verified in pyobs-core 2.41.0:** `GainDevice(label: str, values: list[float] = [])`,
`GainCapabilities(devices: list[GainDevice] = [])`, list index = device; `GainState.gains`
(empty means device 0 only, `gain` stays device 0); `set_gain(gain, device=0)`,
`set_offset(offset, device=0)` (docstring: "Index of the gain the offset belongs to").
`DummyCamera` publishes no `GainCapabilities` and raises `ValueError` for `device != 0`.

**Verified in pyobs-flipro `5b330ae`:** `_GAIN_DEVICES = (("high", 1), ("low", 0))`, so device 0
is "high" (SDK table 1, default 16.5), device 1 is "low" (SDK table 0, default 2.8).
`GainCapabilities` has one `GainDevice` per device, `values` = sorted gains of the SDK table,
read from the camera at connect. `set_offset` only accepts device 0. The table size (58) and
range (0.4 to 16.5) are not in the code, the range is in the pyobs-flipro plan.

- [ ] Pin `pyobs-core>=2.41.0,<3` in `pyproject.toml`, `uv lock`.
- [ ] `_init_gain()`: `caps = await self.comm.get_capabilities(self.module, IGain)`, before
      reading the state (same as `ModeWidget._init()`).
- [ ] No caps, or `caps.devices` empty: today's single gain row, `set_gain(value)` without
      `device` (works with modules on older pyobs-core).
- [ ] With caps: one row per `GainDevice`, built in code (number of rows is dynamic, as in
      `ModeWidget`). Row label = `GainDevice.label`. Row 0 reuses `label_11`/`spinGain` from the
      `.ui` when `values` is empty, otherwise both are hidden and replaced. The offset row is
      moved to the last row (`removeWidget`/`addWidget` on the `groupGain` grid).
- [ ] Editor per device: `QComboBox` (text `f"{v:g}"`, data = float) when `values` is non-empty,
      else `QDoubleSpinBox` as in step 2. Same edited-flag logic as step 2, one flag per device.
- [ ] Fill from `GainState.gains` (fall back to `[state.gain]` when empty). A value not in
      `values` selects the nearest entry and logs a warning.
- [ ] Exposure: `set_gain(value, device=i)` for each edited device, `set_offset` as in step 2.
- [ ] Caps missing at init but a state with `len(gains) > 1` arrives: read the caps again once
      and rebuild the rows (KL4040 publishes caps only after the camera is connected).
- [ ] `VideoWidget`: unchanged (device 0 only), see open question 1.
- [ ] `CHANGELOG.md` "Added" plus the core requirement.
- [ ] `pyrefly`, `ruff`, `black`, full `pytest`.

Tests:

- [ ] No caps: one row, `set_gain` called without `device`.
- [ ] Caps with two devices, values for both: two combo boxes labeled "high" and "low", filled
      from `gains=[16.5, 2.8]`, editing "low" sends `set_gain(x, device=1)` only.
- [ ] Caps with empty `values`: spin box instead of combo box.
- [ ] Offset row is the last row; `set_offset` never gets a `device` other than 0.
- [ ] State value not in `values`: nearest entry selected.
- [ ] Late caps: none at init, state with two gains, rows rebuilt.

Manual check:

- [ ] DummyCamera (no caps): same as step 2, nothing changed.
- [ ] KL4040: two rows "high" and "low" with the table values, set low gain 2.8 to another value,
      expose, both gains in the FITS header as set; offset unchanged.
- [ ] KL4040 GUI started before the camera is connected: rows appear once the module publishes.

## 4. Follow-ups (not in this plan)

- [ ] pyobs-web-client. **Verified:** `VideoView.vue` calls `set_gain` with one positional
      argument (`[gainInput.value]`), so the new optional `device` defaults to 0 and does not
      break it. `CameraView.vue` builds a generic form from the `set_gain`/`set_offset` command
      schemas. **Not checked:** whether the optional `device` parameter now shows up as an extra
      field there and what is sent when it is left empty. Needs a look with a 2.41.0 module.
- [ ] Whether the GUI should show gain/offset at all for modules where `IMode` changes them
      (KL4040 per-mode black level). With step 2 the GUI no longer overwrites them, so this is
      only about display.
- [ ] `fitsheaderswidget.ui` is also out of sync with its `_ui.py` (found in step 1, not looked
      at).

## Open questions (not answered yet)

1. Camera widget only, or video widget too? Recommendation: both in step 2 (the video widget has
   its own bugs: echo and per-keystroke sends), camera widget only in step 3.
2. Combo box of allowed values or spin box with decimals when capabilities exist?
   Recommendation: combo box when `values` is non-empty, spin box otherwise.
3. Only send changed values at exposure start, or always send the GUI values? Recommendation:
   only values the user edited. This reverses part of `6a0e0cd` ("set all values in expose()")
   for gain and offset only.
4. A state update arrives while the user has an unsent edit: keep the edit (and send it at the
   next exposure) or overwrite it (today)? Recommendation: keep the edit, otherwise a KL4040
   `set_binning()` or another client can drop it silently. The brief asked to keep today's
   behavior, so this needs a decision.
5. Offset as integer `QSpinBox` (recommended, matches all modules seen) or `QDoubleSpinBox`
   (matches the `float` type in `GainState`)?

## Risks

- Behavior change: a script or operator relying on "the GUI resets gain/offset to what is shown
  before each exposure" loses that. **Inferred**, no known user.
- Large `.ui` diff in step 1; reviewed separately.
- Late `GainCapabilities` (step 3) is handled by a re-read, not tested against hardware yet.
