from types import SimpleNamespace
from unittest.mock import MagicMock

from pyobs.interfaces import MotionState, RotationState
from pyobs.utils.enums import MotionStatus
from pyobs_gui.rotatorwidget import RotatorWidget


def make_stub() -> SimpleNamespace:
    return SimpleNamespace(
        _rotation=None,
        _position=None,
        _motion_status=MotionStatus.UNKNOWN,
        labelCurAngle=MagicMock(),
        labelCurPosition=MagicMock(),
        labelCurStatus=MagicMock(),
        butSetAngle=MagicMock(),
        setEnabled=MagicMock(),
        signal_update_gui=MagicMock(),
    )


def test_state_is_cached_and_signalled() -> None:
    stub = make_stub()
    RotatorWidget._on_rotation_state(stub, RotationState(rotation=12.5, position=101.0))  # type: ignore[arg-type]
    RotatorWidget._on_motion_state(stub, MotionState(status=MotionStatus.TRACKING))  # type: ignore[arg-type]
    assert (stub._rotation, stub._position, stub._motion_status) == (12.5, 101.0, MotionStatus.TRACKING)
    assert stub.signal_update_gui.emit.call_count == 2


def test_update_gui_shows_angle_and_position() -> None:
    stub = make_stub()
    stub._rotation, stub._position, stub._motion_status = 12.5, 101.0, MotionStatus.TRACKING
    RotatorWidget.update_gui(stub)  # type: ignore[arg-type]
    stub.labelCurAngle.setText.assert_called_once_with("12.500°")
    stub.labelCurPosition.setText.assert_called_once_with("101.000°")
    stub.butSetAngle.setEnabled.assert_called_once_with(True)


def test_module_without_position() -> None:
    stub = make_stub()
    stub._rotation, stub._motion_status = 0.0, MotionStatus.IDLE
    RotatorWidget.update_gui(stub)  # type: ignore[arg-type]
    stub.labelCurPosition.setText.assert_called_once_with("")


def test_set_disabled_while_homing_and_before_first_state() -> None:
    for status in (MotionStatus.INITIALIZING, MotionStatus.PARKED, MotionStatus.UNKNOWN):
        stub = make_stub()
        stub._rotation, stub._motion_status = 3.0, status
        RotatorWidget.update_gui(stub)  # type: ignore[arg-type]
        stub.butSetAngle.setEnabled.assert_called_once_with(False)
