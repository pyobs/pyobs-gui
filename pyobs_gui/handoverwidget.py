from __future__ import annotations

from typing import TYPE_CHECKING, Any, NamedTuple

from pyobs.interfaces import HandoverDevice, HandoverState, HandoverStatus, IHandover
from pyobs.utils.time import Time
from PySide6 import QtCore, QtWidgets  # type: ignore

from .base import BaseWidget
from .utils import QAsyncMessageBox

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine

# The module publishes at least every 30 s. An older state, or one from the future (a wrong clock), says nothing about now.
MAX_STATE_AGE = 60.0

SAFE, BUSY, UNKNOWN = "safe", "busy", "unknown"
_COLORS = {SAFE: "#1e7e34", BUSY: "#b02a37", UNKNOWN: "#9a6700"}


class Summary(NamedTuple):
    kind: str
    title: str
    detail: str


_UNKNOWN = Summary(
    UNKNOWN,
    "Unknown, do not unplug",
    "There is no current status. The module may be offline, or the clock of this computer is wrong.",
)


def is_current(state: HandoverState | None, now: Time) -> bool:
    return state is not None and abs((now - state.time).sec) <= MAX_STATE_AGE


def summarize(state: HandoverState | None, now: Time) -> Summary:
    """What the state means for somebody who is about to unplug a device. A wrong "safe" can damage hardware."""
    if state is None or not is_current(state, now):
        return _UNKNOWN
    if state.status == HandoverStatus.RELEASED and state.safe is True:
        return Summary(SAFE, "Safe to unplug", "All modules are stopped.")
    if state.status == HandoverStatus.IN_SERVICE:
        return Summary(BUSY, "In use, do not unplug", "The devices are in service.")
    if state.status == HandoverStatus.RELEASING:
        return Summary(BUSY, "Not ready yet, do not unplug", "The devices are being taken out of service.")
    if state.status == HandoverStatus.RETURNING:
        return Summary(BUSY, "Coming back, do not unplug", "The devices are being brought back into service.")
    return _UNKNOWN


def _format_time(t: Time | None) -> str:
    return f"{t.iso[:16]} UTC" if t is not None else ""


class HandoverWidget(BaseWidget):
    """Shows whether devices can be unplugged, takes them out of service and brings them back."""

    signal_update_gui = QtCore.Signal()

    def __init__(self, **kwargs: Any):
        BaseWidget.__init__(self, **kwargs)
        self._state: HandoverState | None = None
        # a question is open or a command is running
        self._busy = False

        self.labelTitle = QtWidgets.QLabel()
        self.labelDetail = QtWidgets.QLabel()
        self.labelNextStart = QtWidgets.QLabel()
        for label in (self.labelTitle, self.labelDetail, self.labelNextStart):
            label.setWordWrap(True)
            # may contain messages of other modules
            label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.frame = QtWidgets.QFrame()
        self.frame.setObjectName("handoverBanner")
        banner = QtWidgets.QVBoxLayout(self.frame)
        banner.addWidget(self.labelTitle)
        banner.addWidget(self.labelDetail)

        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Device", "Status", "Temperature", "Measured", "Message"])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)

        self.buttonHandOver = QtWidgets.QPushButton("Take out of service")
        self.buttonTakeBack = QtWidgets.QPushButton("Bring back into service")
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self.buttonHandOver)
        buttons.addWidget(self.buttonTakeBack)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.frame)
        layout.addWidget(self.labelNextStart)
        layout.addWidget(self.table)
        layout.addLayout(buttons)

        self.signal_update_gui.connect(self.update_gui)
        self.buttonHandOver.clicked.connect(self._hand_over_clicked)
        self.buttonTakeBack.clicked.connect(self._take_back_clicked)

        # An old state has to become "unknown" by itself. Not done with update_func, which stops when the module isn't
        # ready, and that would leave the last "safe" on the screen.
        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self.update_gui)
        self._timer.start(1000)

        self.update_gui()

    async def _init(self) -> None:
        await self._init_once("state", self.comm.subscribe_state, self.module, IHandover, self._on_state)
        await self._fetch_permitted_methods()
        self.signal_update_gui.emit()

    def _on_state(self, state: HandoverState) -> None:
        self._state = state
        self.signal_update_gui.emit()

    def update_gui(self) -> None:
        now = Time.now()
        summary = summarize(self._state, now)
        current = self._state if is_current(self._state, now) else None

        self.labelTitle.setText(summary.title)
        self.labelDetail.setText(
            f"{summary.detail}\n{current.message}" if current is not None and current.message else summary.detail
        )
        self.frame.setStyleSheet(
            f"#handoverBanner {{ background-color: {_COLORS[summary.kind]}; border-radius: 6px; }}"
            "#handoverBanner QLabel { color: white; }"
        )
        font = self.labelTitle.font()
        font.setPointSize(18)
        font.setBold(True)
        self.labelTitle.setFont(font)

        next_start = current.next_start if current is not None else None
        self.labelNextStart.setVisible(next_start is not None)
        self.labelNextStart.setText(f"Taken out of service automatically: {_format_time(next_start)}")

        self._show_devices(self._state.devices if self._state is not None else [], current is not None)

        released = self._state is not None and self._state.status in (HandoverStatus.RELEASING, HandoverStatus.RELEASED)
        self.buttonHandOver.setEnabled(not self._busy and not released and self.permitted("hand_over"))
        self.buttonTakeBack.setEnabled(not self._busy and released and self.permitted("take_back"))

    def _show_devices(self, devices: list[HandoverDevice], current: bool) -> None:
        self.table.setRowCount(len(devices))
        for row, d in enumerate(devices):
            texts = (
                d.name,
                str(d.status).replace("_", " ") if current else "unknown",
                f"{d.temperature:.1f} °C" if d.temperature is not None else "",
                _format_time(d.temperature_time),
                d.message or "",
            )
            for column, text in enumerate(texts):
                item = self.table.item(row, column)
                if item is None:
                    item = QtWidgets.QTableWidgetItem()
                    self.table.setItem(row, column, item)
                if item.text() != text:
                    item.setText(text)

    def _hand_over_clicked(self) -> None:
        self.run_background(self._run, self._hand_over)

    def _take_back_clicked(self) -> None:
        self.run_background(self._run, self._take_back)

    async def _run(self, command: Callable[[], Coroutine[Any, Any, None]]) -> None:
        # not with run_background(disable=...), since the timer would enable the button again
        if self._busy:
            return
        self._busy = True
        self.update_gui()
        try:
            await command()
        finally:
            self._busy = False
            self.update_gui()

    async def _confirm(self, title: str, text: str) -> bool:
        answer = await QAsyncMessageBox.question(self, title, text)
        return bool(answer == QtWidgets.QMessageBox.StandardButton.Yes)

    async def _hand_over(self) -> None:
        if await self._confirm(
            "Take out of service", "This stops the robot, if there is one, and the modules of all devices. Go on?"
        ):
            async with self.comm.proxy(self.module, IHandover) as proxy:
                await proxy.hand_over()

    async def _take_back(self) -> None:
        if await self._confirm(
            "Bring back into service",
            "Are all devices connected, and is nothing in the way of the telescope?\n\n"
            "The modules are started again, and afterwards the robot, if there is one.",
        ):
            async with self.comm.proxy(self.module, IHandover) as proxy:
                await proxy.take_back()


__all__ = ["HandoverWidget"]
