import logging
from typing import Any

from PySide6 import QtWidgets, QtCore  # type: ignore

from pyobs.interfaces import IRotation, RotationState, IMotion, MotionState
from pyobs.utils.enums import MotionStatus
from .base import BaseWidget
from .qt.rotatorwidget_ui import Ui_RotatorWidget

log = logging.getLogger(__name__)

# statuses in which the angle can be set (not while homing, parked or in error)
_SETTABLE = [MotionStatus.SLEWING, MotionStatus.TRACKING, MotionStatus.IDLE, MotionStatus.POSITIONED]

# the interface defines no range, so the dialog is permissive and the module rejects what it cannot do
_ANGLE_LIMIT = 3600.0


class RotatorWidget(BaseWidget, Ui_RotatorWidget):
    """Sidebar widget for any IRotation module, e.g. a field derotator or an instrument rotator.

    The angle is what set_rotation() takes: an offset on top of the tracked orientation for a device that
    follows the field rotation, otherwise the mechanical position (see IRotation). The mechanical angle is
    shown separately if the module publishes it.
    """

    signal_update_gui = QtCore.Signal()

    def __init__(self, **kwargs: Any):
        BaseWidget.__init__(self, **kwargs)
        self.setupUi(self)  # type: ignore

        # cached state
        self._rotation: float | None = None
        self._position: float | None = None
        self._motion_status = MotionStatus.UNKNOWN

        # connect signals
        self.signal_update_gui.connect(self.update_gui)
        self.butSetAngle.clicked.connect(self._set_angle)

        # button colors
        self.colorize_button(self.butSetAngle, QtCore.Qt.GlobalColor.green)

    async def _init(self) -> None:
        await self.comm.subscribe_state(self.module, IRotation, self._on_rotation_state)
        await self.comm.subscribe_state(self.module, IMotion, self._on_motion_state)

    def _on_rotation_state(self, state: RotationState) -> None:
        self._rotation = state.rotation
        self._position = state.position
        self.signal_update_gui.emit()

    def _on_motion_state(self, state: MotionState) -> None:
        self._motion_status = state.status
        self.signal_update_gui.emit()

    def update_gui(self) -> None:
        self.setEnabled(True)
        self.labelCurStatus.setText(self._motion_status)
        self.labelCurAngle.setText("" if self._rotation is None else f"{self._rotation:.3f}°")
        self.labelCurPosition.setText("" if self._position is None else f"{self._position:.3f}°")
        self.butSetAngle.setEnabled(self._motion_status in _SETTABLE)

    def _set_angle(self) -> None:
        value = self._rotation or 0.0
        new_value, ok = QtWidgets.QInputDialog.getDouble(
            self, "Rotator", "New angle [deg]", value, -_ANGLE_LIMIT, _ANGLE_LIMIT, 3
        )
        if ok:
            self.run_background(self._set_angle_async, new_value)

    async def _set_angle_async(self, new_value: float) -> None:
        async with self.comm.proxy(self.module, IRotation) as proxy:
            await proxy.set_rotation(new_value)


__all__ = ["RotatorWidget"]
