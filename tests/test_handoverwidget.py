import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import astropy.units as u
import pytest
from pyobs.interfaces import HandoverDevice, HandoverDeviceStatus, HandoverState, HandoverStatus
from pyobs.utils.time import Time
from PySide6 import QtWidgets
from pytest_mock import MockerFixture

from pyobs_gui.handoverwidget import BUSY, MAX_STATE_AGE, SAFE, UNKNOWN, HandoverWidget, summarize
from pyobs_gui.utils import _live_dialogs

NOW = Time("2026-12-31T18:00:00")


def state(status: HandoverStatus = HandoverStatus.RELEASED, safe: bool = True, age: float = 5, **kwargs: Any) -> Any:
    return HandoverState(status=status, safe=safe, time=NOW - age * u.second, **kwargs)


def test_safe_only_if_released_and_current() -> None:
    assert summarize(state(), NOW).kind == SAFE
    assert summarize(state(safe=False), NOW).kind == UNKNOWN
    assert summarize(None, NOW).kind == UNKNOWN
    for status in (HandoverStatus.IN_SERVICE, HandoverStatus.RELEASING, HandoverStatus.RETURNING):
        # whatever the flag says
        assert summarize(state(status, safe=True), NOW).kind == BUSY


def test_old_or_future_state_is_unknown() -> None:
    assert summarize(state(age=MAX_STATE_AGE - 1), NOW).kind == SAFE
    assert summarize(state(age=MAX_STATE_AGE + 1), NOW).kind == UNKNOWN
    assert summarize(state(age=-MAX_STATE_AGE - 1), NOW).kind == UNKNOWN


@pytest.fixture
def widget(mocker: MockerFixture) -> HandoverWidget:
    mocker.patch("pyobs_gui.handoverwidget.Time.now", return_value=NOW)
    return HandoverWidget()


def cell(widget: HandoverWidget, column: int) -> str:
    item = widget.table.item(0, column)
    assert item is not None
    return item.text()


def buttons(widget: HandoverWidget) -> tuple[bool, bool]:
    return widget.buttonHandOver.isEnabled(), widget.buttonTakeBack.isEnabled()


def test_starts_unknown(widget: HandoverWidget) -> None:
    assert widget.labelTitle.text() == "Unknown, do not unplug"


def test_safe_expires_without_a_new_state(widget: HandoverWidget, mocker: MockerFixture) -> None:
    device = HandoverDevice(
        name="camera", status=HandoverDeviceStatus.STOPPED, temperature=19.6, temperature_time=NOW - 5 * u.minute
    )
    widget._on_state(state(devices=[device]))
    assert widget.labelTitle.text() == "Safe to unplug"
    assert [cell(widget, i) for i in range(4)] == ["camera", "stopped", "19.6 °C", "2026-12-31 17:55 UTC"]

    # only the timer goes on, and it doesn't depend on the module being ready
    assert widget._timer.isActive()
    mocker.patch("pyobs_gui.handoverwidget.Time.now", return_value=NOW + 2 * u.minute)
    widget._timer.timeout.emit()
    assert widget.labelTitle.text() == "Unknown, do not unplug"
    assert cell(widget, 1) == "unknown"


def test_buttons(widget: HandoverWidget) -> None:
    for status, expected in (
        (HandoverStatus.IN_SERVICE, (True, False)),
        (HandoverStatus.RELEASING, (False, True)),
        (HandoverStatus.RELEASED, (False, True)),
        (HandoverStatus.RETURNING, (True, False)),
    ):
        widget._on_state(state(status))
        assert buttons(widget) == expected
    widget._permitted_methods = set()
    widget.update_gui()
    assert buttons(widget) == (False, False)


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", ["Yes", "No"])
async def test_commands_are_confirmed(widget: HandoverWidget, answer: str) -> None:
    proxy = AsyncMock()
    comm = MagicMock()
    comm.proxy.return_value.__aenter__ = AsyncMock(return_value=proxy)
    comm.proxy.return_value.__aexit__ = AsyncMock(return_value=None)
    widget._comm, widget.modules = comm, ["handover"]
    seen: list[tuple[bool, bool]] = []

    def answer_dialog() -> None:
        # the timer goes on while the question is open
        widget.update_gui()
        seen.append(buttons(widget))
        (dialog,) = _live_dialogs
        dialog.button(getattr(QtWidgets.QMessageBox.StandardButton, answer)).click()

    for status, button, method in (
        (HandoverStatus.IN_SERVICE, widget.buttonHandOver, proxy.hand_over),
        (HandoverStatus.RELEASED, widget.buttonTakeBack, proxy.take_back),
    ):
        widget._on_state(state(status))
        button.click()
        await asyncio.sleep(0.05)
        answer_dialog()
        await asyncio.sleep(0.05)
        assert method.await_count == (1 if answer == "Yes" else 0)
        assert button.isEnabled()
    assert seen == [(False, False)] * 2
