import asyncio
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest
from PySide6 import QtWidgets

from pyobs.interfaces import GainCapabilities, GainDevice, GainState, IBinning, IDataSequence, IGain
from pyobs_gui.camerawidget import CameraWidget


class _AsyncProxyCM:
    """Mimics Comm.safe_proxy()'s async context manager, yielding a fixed proxy (or None)."""

    def __init__(self, value):
        self._value = value

    async def __aenter__(self):
        return self._value

    async def __aexit__(self, *exc_info):
        return False


class FakeComm:
    """Only implements what CameraWidget.expose() touches; every optional interface except
    IDataSequence resolves to "not supported" (proxy is None)."""

    def __init__(self, data_sequence_proxy=None):
        self._data_sequence_proxy = data_sequence_proxy

    def safe_proxy(self, module, interface):
        value = self._data_sequence_proxy if interface is IDataSequence else None
        return _AsyncProxyCM(value)


def make_widget(data_sequence_proxy) -> CameraWidget:
    widget = CameraWidget()
    widget.modules = ["camera"]
    widget._comm = FakeComm(data_sequence_proxy=data_sequence_proxy)  # pyrefly: ignore [bad-assignment]
    widget.datadisplay.grab_data = AsyncMock()
    return widget


@pytest.mark.asyncio
async def test_expose_uses_server_side_sequence_when_broadcasting(qapp) -> None:
    proxy = SimpleNamespace(grab_sequence=AsyncMock())
    widget = make_widget(proxy)
    widget.checkBroadcast.setChecked(True)
    widget.spinCount.setValue(3)

    # expose() is now a sync slot that routes through run_background(); exercise the async
    # sequence logic directly here (the slot -> run_background routing is covered end-to-end)
    await widget._do_expose()

    proxy.grab_sequence.assert_awaited_once_with(3, True)
    widget.datadisplay.grab_data.assert_not_called()
    widget.close()


@pytest.mark.asyncio
async def test_expose_falls_back_to_client_side_loop_when_not_broadcasting(qapp) -> None:
    """Regression test: grab_sequence() has no way to hand a filename back to the caller, so
    without broadcasting, taking the server-side sequence path would leave the GUI with no way
    to learn an image is ready and nothing would ever be displayed (issue #122)."""
    proxy = SimpleNamespace(grab_sequence=AsyncMock())
    widget = make_widget(proxy)
    widget.checkBroadcast.setChecked(False)
    widget.spinCount.setValue(2)

    await widget._do_expose()

    proxy.grab_sequence.assert_not_called()
    assert widget.datadisplay.grab_data.await_count == 2
    widget.datadisplay.grab_data.assert_awaited_with(False)
    widget.close()


@pytest.mark.asyncio
async def test_expose_falls_back_when_module_has_no_data_sequence_support(qapp) -> None:
    widget = make_widget(data_sequence_proxy=None)
    widget.checkBroadcast.setChecked(True)
    widget.spinCount.setValue(1)

    await widget._do_expose()

    assert widget.datadisplay.grab_data.await_count == 1
    widget.datadisplay.grab_data.assert_awaited_with(True)
    widget.close()


class GainComm:
    """Resolves IGain and IBinning to the given proxies, every other interface to "not supported"."""

    def __init__(self, gain_proxy, binning_proxy=None, caps=None):
        self._proxies = {IGain: gain_proxy, IBinning: binning_proxy}
        self.caps = caps
        self.subscribed = []

    async def get_capabilities(self, module, interface):
        return self.caps if interface is IGain else None

    async def subscribe_state(self, module, interface, callback):
        self.subscribed.append(callback)

    def safe_proxy(self, module, interface):
        return _AsyncProxyCM(self._proxies.get(interface))


def make_gain_widget(gain_proxy, binning_proxy=None, caps=None) -> CameraWidget:
    widget = CameraWidget()
    widget.modules = ["camera"]
    widget._comm = GainComm(gain_proxy, binning_proxy, caps)  # pyrefly: ignore [bad-assignment]
    widget.datadisplay.grab_data = AsyncMock()
    widget.checkBroadcast.setChecked(False)
    widget.spinCount.setValue(1)
    return widget


def test_gain_state_shows_decimals_and_large_offsets(qapp) -> None:
    widget = CameraWidget()
    widget._update_gain(GainState(gain=16.5, offset=15680))
    assert widget.spinGain.value() == 16.5
    assert widget.spinGainOffset.value() == 15680
    widget._update_gain(GainState(gain=2.8, offset=0))
    assert widget.spinGain.value() == 2.8
    assert widget.spinGainOffset.value() == 0
    widget.close()


def test_gain_state_is_not_an_edit(qapp) -> None:
    widget = CameraWidget()
    widget._update_gain(GainState(gain=16.5, offset=15680))
    assert widget._gain_edited == set()
    assert not widget._offset_edited
    widget.close()


@pytest.mark.asyncio
async def test_expose_without_edits_sends_no_gain_and_offset(qapp) -> None:
    gain = SimpleNamespace(set_gain=AsyncMock(), set_offset=AsyncMock())
    widget = make_gain_widget(gain)
    widget._update_gain(GainState(gain=16.5, offset=15680))

    await widget._do_expose()

    gain.set_gain.assert_not_called()
    gain.set_offset.assert_not_called()
    widget.close()


@pytest.mark.asyncio
async def test_expose_sends_only_the_edited_value_once(qapp) -> None:
    gain = SimpleNamespace(set_gain=AsyncMock(), set_offset=AsyncMock())
    widget = make_gain_widget(gain)
    widget._update_gain(GainState(gain=16.5, offset=15680))
    widget.spinGain.setValue(12.5)

    await widget._do_expose()
    gain.set_gain.assert_awaited_once_with(12.5)
    gain.set_offset.assert_not_called()

    # the edit is sent, so the next exposure sends nothing
    await widget._do_expose()
    gain.set_gain.assert_awaited_once()
    widget.close()


@pytest.mark.asyncio
async def test_expose_sends_edited_offset(qapp) -> None:
    gain = SimpleNamespace(set_gain=AsyncMock(), set_offset=AsyncMock())
    widget = make_gain_widget(gain)
    widget.spinGainOffset.setValue(15700)

    await widget._do_expose()

    gain.set_offset.assert_awaited_once_with(15700)
    gain.set_gain.assert_not_called()
    widget.close()


@pytest.mark.asyncio
async def test_state_update_during_binning_does_not_change_what_is_sent(qapp) -> None:
    """set_binning() makes a KL4040 publish a new gain state, which arrives while _do_expose() waits."""
    gain = SimpleNamespace(set_gain=AsyncMock(), set_offset=AsyncMock())

    async def set_binning(x: int, y: int) -> None:
        widget._update_gain(GainState(gain=16.5, offset=15800))

    widget = make_gain_widget(gain, SimpleNamespace(set_binning=set_binning))
    widget.comboBinning.addItems(["1x1", "2x2"])
    widget.spinGain.setValue(12.5)

    await widget._do_expose()

    gain.set_gain.assert_awaited_once_with(12.5)
    gain.set_offset.assert_not_called()
    # the edit was read before the wait, so the display follows the module again
    assert widget.spinGainOffset.value() == 15800
    widget.close()


def test_state_update_keeps_an_unsent_edit(qapp) -> None:
    widget = CameraWidget()
    widget._update_gain(GainState(gain=16.5, offset=15680))
    widget.spinGain.setValue(12.5)

    widget._update_gain(GainState(gain=2.8, offset=15800))

    assert widget.spinGain.value() == 12.5  # edited, kept
    assert widget.spinGainOffset.value() == 15800  # not edited, follows the module
    widget.close()


# ── several gain devices ───────────────────────────────────────────────────

_KEPLER_GAINS = [0.4, 2.8, 6.2, 16.5]
_KEPLER_CAPS = GainCapabilities(
    devices=[GainDevice(label="high", values=_KEPLER_GAINS), GainDevice(label="low", values=_KEPLER_GAINS)]
)


def _combos(widget: CameraWidget) -> list[QtWidgets.QComboBox]:
    return [cast("QtWidgets.QComboBox", e) for e in widget._gain_editors]


def _gain_proxy(state: GainState | None = None) -> SimpleNamespace:
    return SimpleNamespace(set_gain=AsyncMock(), set_offset=AsyncMock(), wait_for_state=AsyncMock(return_value=state))


@pytest.mark.asyncio
async def test_no_capabilities_keeps_the_single_gain_row(qapp) -> None:
    gain = _gain_proxy(GainState(gain=16.5, offset=15680))
    widget = make_gain_widget(gain)

    await widget._init_gain()

    assert widget._gain_editors == [widget.spinGain]
    assert widget.spinGain.value() == 16.5
    widget.spinGain.setValue(12.5)
    await widget._do_expose()
    # an old module may not know the device argument
    gain.set_gain.assert_awaited_once_with(12.5)
    widget.close()


@pytest.mark.asyncio
async def test_two_devices_get_two_combo_boxes_filled_from_the_state(qapp) -> None:
    gain = _gain_proxy(GainState(gain=16.5, gains=[16.5, 2.8], offset=15680))
    widget = make_gain_widget(gain, caps=_KEPLER_CAPS)

    await widget._init_gain()

    high, low = _combos(widget)
    assert [e.itemText(i) for e in (high, low) for i in range(e.count())] == ["0.4", "2.8", "6.2", "16.5"] * 2
    assert high.currentData() == 16.5
    assert low.currentData() == 2.8
    assert [label.text() for label in widget._gain_labels] == ["Gain (high):", "Gain (low):"]
    assert not widget.spinGain.isVisibleTo(widget.groupGain)
    widget.close()


@pytest.mark.asyncio
async def test_editing_the_low_gain_sends_only_that_device(qapp) -> None:
    gain = _gain_proxy(GainState(gain=16.5, gains=[16.5, 2.8], offset=15680))
    widget = make_gain_widget(gain, caps=_KEPLER_CAPS)
    await widget._init_gain()

    _combos(widget)[1].setCurrentIndex(2)  # 6.2
    await widget._do_expose()

    gain.set_gain.assert_awaited_once_with(6.2, device=1)
    gain.set_offset.assert_not_called()

    await widget._do_expose()
    gain.set_gain.assert_awaited_once()
    widget.close()


@pytest.mark.asyncio
async def test_offset_is_the_last_row_and_has_no_device(qapp) -> None:
    gain = _gain_proxy(GainState(gain=16.5, gains=[16.5, 2.8], offset=15680))
    widget = make_gain_widget(gain, caps=_KEPLER_CAPS)
    await widget._init_gain()

    assert widget.gridLayout.getItemPosition(widget.gridLayout.indexOf(widget.spinGainOffset))[:2] == (2, 1)

    widget.spinGainOffset.setValue(15700)
    await widget._do_expose()
    gain.set_offset.assert_awaited_once_with(15700)
    widget.close()


@pytest.mark.asyncio
async def test_device_without_values_gets_a_spin_box(qapp) -> None:
    caps = GainCapabilities(devices=[GainDevice(label="a"), GainDevice(label="b")])
    gain = _gain_proxy(GainState(gain=3.5, gains=[3.5, 7.25], offset=0))
    widget = make_gain_widget(gain, caps=caps)

    await widget._init_gain()

    first, second = widget._gain_editors
    assert first is widget.spinGain
    assert isinstance(second, QtWidgets.QDoubleSpinBox)
    assert (first.value(), second.value()) == (3.5, 7.25)
    second.setValue(8.0)
    await widget._do_expose()
    gain.set_gain.assert_awaited_once_with(8.0, device=1)
    widget.close()


@pytest.mark.asyncio
async def test_state_value_not_in_the_list_selects_the_nearest_entry(qapp) -> None:
    gain = _gain_proxy(GainState(gain=16.5, gains=[16.5, 3.0], offset=0))
    widget = make_gain_widget(gain, caps=_KEPLER_CAPS)

    await widget._init_gain()

    assert _combos(widget)[1].currentData() == 2.8
    widget.close()


@pytest.mark.asyncio
async def test_capabilities_that_arrive_late_rebuild_the_rows(qapp) -> None:
    """The KL4040 publishes its capabilities only after the camera is connected."""
    gain = _gain_proxy(GainState(gain=16.5, offset=15680))
    comm_caps = GainComm(gain, caps=None)
    widget = make_gain_widget(gain)
    widget._comm = comm_caps  # pyrefly: ignore [bad-assignment]
    await widget._init_gain()
    assert len(widget._gain_editors) == 1

    comm_caps.caps = _KEPLER_CAPS
    widget.run_background = lambda func, *args: asyncio.ensure_future(func(*args))  # type: ignore[method-assign]
    widget._update_gain(GainState(gain=16.5, gains=[16.5, 2.8], offset=15680))
    await asyncio.sleep(0)
    await asyncio.sleep(0)

    assert len(widget._gain_editors) == 2
    assert _combos(widget)[1].currentData() == 2.8
    widget.close()


@pytest.mark.asyncio
async def test_late_capabilities_are_read_only_once(qapp) -> None:
    gain = _gain_proxy(GainState(gain=16.5, offset=15680))
    widget = make_gain_widget(gain)
    await widget._init_gain()
    calls = []
    widget.run_background = lambda func, *args: calls.append(func)  # type: ignore[method-assign]

    widget._update_gain(GainState(gain=16.5, gains=[16.5, 2.8], offset=0))
    widget._update_gain(GainState(gain=16.5, gains=[16.5, 2.8], offset=0))

    assert len(calls) == 1
    widget.close()
