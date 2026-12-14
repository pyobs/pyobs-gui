from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from pyobs.interfaces import GainState, IBinning, IDataSequence, IGain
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

    def __init__(self, gain_proxy, binning_proxy=None):
        self._proxies = {IGain: gain_proxy, IBinning: binning_proxy}

    def safe_proxy(self, module, interface):
        return _AsyncProxyCM(self._proxies.get(interface))


def make_gain_widget(gain_proxy, binning_proxy=None) -> CameraWidget:
    widget = CameraWidget()
    widget.modules = ["camera"]
    widget._comm = GainComm(gain_proxy, binning_proxy)  # pyrefly: ignore [bad-assignment]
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
    assert not widget._gain_edited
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
