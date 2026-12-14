# Design/planning docs

pyobs-gui keeps its own implementation plans in this directory (`YYYY-MM-DD-<slug>.md`), following
the same conventions as `pyobs-core`'s `specs/` tree. Older design docs, implementation plans, and
ADRs that concern `pyobs-gui` live in `pyobs-core`'s `specs/` tree instead (`specs/design/`,
`specs/plans/`, `specs/adrs/`), each tagged with a `Repos:` line naming every repo it concerns. See
`pyobs-core/CLAUDE.md`'s "Cross-repo docs" section.

## Local plans

- `2026-10-04-desktop-notifications.md` — **implemented, macOS untested (#226)**. Desktop notifications for
  module `ERROR` and log `ERROR`/`CRITICAL`, no tray icon (`desktop-notifier` behind a small
  interface), startup summary, per-module and global rate limits, click raises the window. GNOME,
  KDE, Windows and macOS in scope. Lists what needs a spike on each first. Checklist in
  `plans/2026-10-04-desktop-notifications.md`.
- `2026-10-04-settings-dialog.md` — **implemented (issues #168, #185, #186)**. Repos: pyobs-gui,
  pyobs-core. One settings schema, YAML config in YAML mode, standalone-only settings dialog
  (notifications, VFS roots, live apply). Checklist in `plans/2026-10-04-settings-dialog.md`.
- `2026-09-29-live-view-mjpeg-raw.md` — **implemented** (issue #182), manual GUI test pending. Per-camera live-view mode:
  MJPEG with server-side stretch or raw stream with client-side stretch, fit-to-widget
  downsampling, settings remembered per camera. Zoom + server-side crop deferred.
- `2026-09-14-stacked-widget-scroll-fallback.md` — **implemented**. `stackedWidget` wrapped in a
  `QScrollArea` (`stackedWidgetScroll`) as a general fallback once a module page can't shrink
  further, instead of every such floor needing its own individual fix. The flagged
  mouse-wheel-over-spinbox papercut was confirmed real (not just theoretical) and fixed via
  `nowheelfilter.py`'s app-wide event filter.
- `2026-09-14-fitswidget-toolbar-overflow.md` — **implemented, closed**. Repos: qfitswidget
  (hosted here since qfitswidget has no `specs/` of its own). Responsive Cuts/Stretch/Colormap
  toolbar in `QFitsWidget`: hide-then-overflow (not wrap) as width shrinks, `QMenu`/`QWidgetAction`
  overflow for the two checkboxes, manual-cuts fields hidden outright whenever Cuts ≠ Manual.
  Released in qfitswidget v1.1.3; this repo's floor bumped and released in v2.4.2. Eight real bugs
  found via live testing, not just the isolated headless tests — see the plan doc's
  "Implementation notes" for the full list (a chicken-and-egg minimumSizeHint deadlock, missing
  hysteresis, a `uv run` auto-sync trap that silently discarded an editable install across several
  rounds of "still broken" reports, a `QWidgetAction` deleteLater() crash, and a one-tier-deep
  repeat of the minimumSizeHint bug).
- `2026-08-31-irobotic-widgets.md` — **implemented, closed (issue #825, PR #155, `5794186`)**.
  `RoboticWidget` / `ScheduleWidget` for `IRobotic`/`IRoboticScheduler`.
- `2026-08-28-structuredconfig-widget.md` — **proposed (issue #154)**. Generic
  `StructuredConfigWidget`: schema-driven, auto-built editable form for `IStructuredConfig`
  modules (from `ConfigSchema` capabilities + `ConfigAppliedState` + `set_config`).
- `2026-08-28-gui-main-vs-sidebar-widgets.md` — **implemented, closed (PR #157, `b7a14a6`;
  released `v2.3.0`)**. Issue #150 closed. Explicit main-widget/sidebar-widget distinction,
  automatic tab pages for multi-widget modules (shared sidebar, merge-per-interface custom
  config, standalone parity), `sidebar_preferred` promotion rule, universal sidebar container,
  `paired_sidebar_widget` mechanism (D6, still no consumer — the video-widget split below ended up
  not needing it). Post-merge follow-ups: sidebar-fill dedup + D5 sidebar-failure isolation + 3
  other review findings (`fccf0e0`), FITS-headers sidebar box alignment (`1e89069`),
  vertical-only scrollable sidebar (`f05bcba`).
- `2026-09-01-gui-video-widget-split.md` — **implemented, closed, released `v2.3.0`**. Split
  `VideoWidget` into two independent main widgets (`VideoWidget` "Live View" + new
  `VideoGrabWidget` "FITS Image"), both matched on `IVideo`, rendered as separate tabs — turned out
  not to need the `paired_sidebar_widget` mechanism (D6) the draft was written for; the two halves
  never shared state to begin with. Same release also carries two unplanned same-day fixes with no
  dedicated doc: `CameraWidget`'s control panel clipping its right edge (`scrollArea` sized off a
  stale `.ui` width hint instead of real content, `c22d7c7`) and `ModeWidget`'s edit button staying
  permanently disabled for an `IMode` module with no `IMotion` (`1439437`).
- `2026-08-21-gui-widget-startup-responsiveness.md` — **implemented, closed 2026-08-23 (PR #141,
  `123161b`)**. Make module widgets appear and respond immediately at startup: non-blocking
  `_add_client` with a "Loading…" placeholder page (clicks are never dropped), parallel
  `_init_clients`, drop per-connect O(N) work, plus telescope/camera `_init` fast-follows.
- `2026-08-20-gui-remote-call-error-handling.md` — **implemented, closed 2026-08-20 (PR #138,
  `bfc0a87`)**. Catch exceptions on remote method calls and show them in a messagebox (issue #134):
  route every user-triggered remote call through `run_background`, log throttled background
  failures.

## Relevant from pyobs-core

- `pyobs-core/specs/design/irobotic.md` — `IRobotic` (executor) / `IRoboticScheduler`
  (planner) interfaces + `RoboticWidget` / `ScheduleWidget`. **implemented, closed** (issue #825).
  pyobs-core side shipped in `v2.1.0`; pyobs-gui side is this repo's own
  `2026-08-31-irobotic-widgets.md`, above.
- `pyobs-core/specs/design/gui-standalone-binary.md` — big picture: shipping `pyobs-gui` as a
  single compiled binary that works across sites with no rebuild. **rejected 2026-09-14** — the
  real build came out several GB, not viable as a one-file download. The two pieces below shipped
  independently and aren't affected.
- `pyobs-core/specs/design/gui-install-size-and-standalone-build.md` — slimmed install (1506 to
  716 MB) and the experimental Nuitka binary (764 MB) with its open astropy unit-format issue.
  **dependency split implemented** (`pyobs-gui` 2.6.1, `pyobs-core` 2.14.0), binary experimental.
- `pyobs-core/specs/plans/2026-07-26-gui-interactive-login.md` — interactive login/settings
  dialog to replace the current YAML-config-file requirement (pyobs-core side).
  **implemented, closed** (landed 2026-07-27)
- `pyobs-core/specs/plans/2026-07-27-gui-login-window.md` — the actual login window UI
  (pyobs-gui side, depends on the above). **implemented, closed**
- `pyobs-core/specs/plans/2026-07-27-gui-widget-plugins-and-packaging.md` — external plugin
  directory for custom widgets, plus the `pyside6-deploy` packaging pipeline itself. **abandoned
  2026-09-14** — umbrella goal above rejected; kept for the packaging spikes' findings
- `pyobs-core/specs/plans/2026-07-19-pyobs_2_0_work_plan.md` — the `IRunning.is_running()`
  removal item required updating `mainwindow.py`'s two RPC calls to that method to read
  `IRunning`'s pushed state instead. **implemented, closed**
- `pyobs-core/specs/plans/2026-07-29-gui-navbar-shortcuts.md` — **implemented, closed**.
  Control-group-style keyboard shortcuts for the module sidebar.
- `pyobs-core/specs/plans/2026-07-29-gui-acl-aware-widget-gating.md` — **implemented, closed**.
  Greying out / hiding actions an operator isn't permitted to use, per pyobs-core 2.0 ACLs.
- `pyobs-core/specs/plans/2026-07-29-gui-telescopewidget-layout.md` — proposed/exploratory.
  `TelescopeWidget`'s minimum-width investigation and candidate fixes.
- `pyobs-core/specs/adrs/0010-pyobs-gui-stays-on-qtwidgets-not-qml.md` — accepted. Whether
  `pyobs-gui` should move to Qt Quick/QML; decided to stay on QtWidgets.
- `pyobs-core/specs/plans/2026-07-29-gui-iacquisition-widget.md` — **implemented, closed**. The
  `IAcquisition` widget.
- `pyobs-core/specs/plans/2026-07-29-gui-iautofocus-widget.md` — **implemented, closed**. The
  `IAutoFocus` widget (`AutoFocusWidget` shipped in `4d6a48c`, 2026-07-05).
- `pyobs-core/specs/plans/2026-07-29-gui-iautoguiding-widget.md` — **implemented, closed**. The
  `IAutoGuiding` widget; the follow-up refinement (`OffsetResult`/`OffsetFrame`, arcsec-based
  `GuidingState`) has shipped in both pyobs-core and pyobs-gui.
- `pyobs-core/specs/plans/2026-08-21-basevideo-http-token-auth.md` — **proposed**. Shared-token
  auth + browser login for `BaseVideo` (pyobs-core side); pyobs-gui side is a one-header change
  in `VideoWidget`'s raw-socket GET (design: `pyobs-core/specs/design/basevideo-http-auth.md`).
- `pyobs-core/specs/design/basevideo-live-view.md`: **implemented** (2026-09-29). User-selectable
  live view in `VideoWidget`: MJPEG with server-side stretch for slow links, or `/video.raw` with
  client-side stretch/cuts and crop on zoom. Plan: `pyobs-core/specs/plans/2026-09-29-basevideo-frame-buffer-redesign.md`
  (phase 6).

- [2026-10-14-typed-config-choices.md](2026-10-14-typed-config-choices.md) — **implemented; release pending** (#211). Typed structured-config combo values and
  readable labels; coordinated core capability and provider metadata dependencies.
- [2026-12-14-gain-device-controls.md](2026-12-14-gain-device-controls.md) — **proposed**. Gain with decimals, offsets from 0 and above 9999, send gain/offset at exposure only when edited (the KL4040 black level was overwritten with 9999), then one row per IGain device (pyobs-core 2.41.0). Checklist in `plans/2026-12-14-gain-device-controls.md`.
