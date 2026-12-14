# Plans

Checklist-style implementation plans for pyobs-gui. Each belongs to a design doc in `specs/`.

- `2026-10-04-desktop-notifications.md` — **implemented, macOS untested (#226)**. Desktop notifications (#168): spike on the
  four platforms first, then interface + policy, backend, manager and wiring, dialog test button.
- `2026-10-04-settings-dialog.md` — **implemented**. Settings schema, YAML config and standalone-only
  settings dialog (notifications, VFS roots). Repos: pyobs-gui, pyobs-core.
- `2026-12-14-gain-device-controls.md` — **in progress** (PR A: `.ui` sync and gain/offset fix; PR B, several gain devices, not started). Repos: pyobs-gui.
