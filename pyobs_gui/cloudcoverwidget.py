"""Cloud cover: the ICloudCover state and the latest all-sky image with the cloud maps on top.

The image is the module's overlay product (pyobs-allsky-cloudcover, ``overlay`` config section), announced with a
``NewImageEvent``: the frame as primary HDU, plus ``CLOUDS``, ``EXTINCTION`` and ``LIMMAG`` extensions with the
same pixels. A module without that product only shows the numbers.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
from PySide6 import QtCore, QtGui, QtWidgets  # type: ignore
from qfitswidget import QFitsWidget  # type: ignore

from pyobs.events import Event, NewImageEvent
from pyobs.interfaces import CloudCoverState, ICloudCover
from pyobs.utils.time import Time
from pyobs.vfs import VirtualFileSystem

from .base import BaseWidget, missing_root_message

if TYPE_CHECKING:
    from astropy.io import fits

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Layer:
    """How to draw one map of the overlay product."""

    extension: str
    label: str
    cmap: str
    vmin: float | None = None
    vmax: float | None = None
    # only show cloudy pixels (value 1), clear ones stay transparent
    cloudy_only: bool = False


LAYERS = [
    Layer("CLOUDS", "Clouds", "Reds", 0.0, 1.0, cloudy_only=True),
    Layer("EXTINCTION", "Extinction [mag]", "magma_r", 0.0, 2.0),
    Layer("LIMMAG", "Lim. magnitude [mag]", "viridis"),
]

NO_LAYER = "None"


def layer_data(layer: Layer, data: npt.NDArray[Any]) -> npt.NDArray[np.float64]:
    values = np.asarray(data, dtype=np.float64)
    if layer.cloudy_only:
        return np.where(values >= 0.5, 1.0, np.nan)
    return values


def layer_range(layer: Layer, data: npt.NDArray[np.float64]) -> tuple[float | None, float | None]:
    """The layer's fixed range, or the 2nd to 98th percentile of the data."""
    if layer.vmin is not None and layer.vmax is not None:
        return layer.vmin, layer.vmax
    finite = data[np.isfinite(data)]
    if len(finite) == 0:
        return None, None
    lo, hi = np.percentile(finite, [2, 98])
    return float(lo), float(hi)


def format_value(value: float | None, fmt: str, unit: str = "") -> str:
    if value is None:
        return "N/A"
    return f"{value:{fmt}}{unit}"


def format_age(obs_time: Time | None, now: Time | None = None) -> str:
    if obs_time is None:
        return ""
    now = now or Time.now()
    seconds = int((now - obs_time).sec)
    if seconds < 0:
        return "in the future"
    if seconds < 120:
        return f"{seconds} s ago"
    if seconds < 7200:
        return f"{seconds // 60} min ago"
    return f"{seconds // 3600} h ago"


class CloudCoverWidget(BaseWidget):
    signal_update_state = QtCore.Signal()

    def __init__(self, **kwargs: Any):
        BaseWidget.__init__(self, **kwargs)

        self._state: CloudCoverState | None = None
        self._product: fits.HDUList | None = None
        self._product_filename: str | None = None
        # product that arrived while hidden, drawn on the next show
        self._pending: tuple[fits.HDUList, str] | None = None
        # layer the user picked; None: not picked yet, show the clouds
        self._chosen_layer: str | None = None

        layout = QtWidgets.QHBoxLayout(self)

        # left: the numbers of the state
        panel = QtWidgets.QGroupBox("Cloud cover")
        form = QtWidgets.QFormLayout(panel)
        self._labels: dict[str, QtWidgets.QLabel] = {}
        for key, label in [
            ("total", "Total"),
            ("zenith", "Zenith"),
            ("extinction", "Extinction"),
            ("limiting_magnitude", "Lim. magnitude"),
            ("sky_brightness", "Sky brightness"),
            ("pipeline", "Pipeline"),
            ("obs_time", "Image time"),
            ("age", "Age"),
        ]:
            self._labels[key] = QtWidgets.QLabel()
            form.addRow(label + ":", self._labels[key])
        panel.setSizePolicy(QtWidgets.QSizePolicy.Policy.Maximum, QtWidgets.QSizePolicy.Policy.Preferred)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(panel)
        left.addStretch()
        layout.addLayout(left)

        # right: layer controls and the image
        right = QtWidgets.QVBoxLayout()
        controls = QtWidgets.QHBoxLayout()
        controls.addWidget(QtWidgets.QLabel("Overlay:"))
        self.comboLayer = QtWidgets.QComboBox()
        self.comboLayer.addItem(NO_LAYER)
        controls.addWidget(self.comboLayer)
        controls.addWidget(QtWidgets.QLabel("Opacity:"))
        self.sliderOpacity = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.sliderOpacity.setRange(0, 100)
        self.sliderOpacity.setValue(50)
        # redraw when released, not for every step
        self.sliderOpacity.setTracking(False)
        controls.addWidget(self.sliderOpacity)
        self.labelImage = QtWidgets.QLabel("No image yet: the module sends one with its next result.")
        controls.addWidget(self.labelImage, 1)
        right.addLayout(controls)
        self.imageView = QFitsWidget()
        # an all-sky image has no target in the centre
        self.imageView.center_mark_visible = False
        right.addWidget(self.imageView, 1)
        layout.addLayout(right, 1)

        # the age goes up between results
        self._age_timer = QtCore.QTimer(self)
        self._age_timer.setInterval(1000)
        self._age_timer.timeout.connect(self._update_age)
        self._age_timer.start()

        self.signal_update_state.connect(self.update_state)
        self.comboLayer.currentTextChanged.connect(self._show_layer)
        self.sliderOpacity.valueChanged.connect(self._set_opacity)
        self.update_state()

    async def open(self, **kwargs: Any) -> None:  # type: ignore
        await BaseWidget.open(self, **kwargs)
        # in open(), not _init(): the product is only announced once per result, so don't miss it while hidden
        await self.register_event(NewImageEvent, self._on_new_image)

    async def _init(self) -> None:
        await self._init_once("state", self.comm.subscribe_state, self.module, ICloudCover, self._on_state)

    def _on_state(self, state: CloudCoverState) -> None:
        self._state = state
        self.signal_update_state.emit()

    def _result(self) -> CloudCoverState | None:
        """The state, if it holds a result: before the first one, the module publishes an empty placeholder."""
        return self._state if self._state is not None and self._state.pipeline else None

    def update_state(self) -> None:
        s = self._result()
        labels = self._labels
        labels["total"].setText(format_value(None if s is None else _percent(s.total), ".0f", " %"))
        labels["zenith"].setText(format_value(None if s is None else _percent(s.zenith), ".0f", " %"))
        labels["extinction"].setText(format_value(None if s is None else s.extinction, ".2f", " mag"))
        labels["limiting_magnitude"].setText(format_value(None if s is None else s.limiting_magnitude, ".1f", " mag"))
        labels["sky_brightness"].setText(format_value(None if s is None else s.sky_brightness, ".1f", " mag/″²"))
        labels["pipeline"].setText("no result yet" if s is None else s.pipeline)
        labels["obs_time"].setText("" if s is None else s.obs_time.strftime("%Y-%m-%d %H:%M:%S UT"))
        self._update_age()

    def _update_age(self) -> None:
        s = self._result()
        self._labels["age"].setText(format_age(None if s is None else s.obs_time))

    async def _on_new_image(self, event: Event, sender: str) -> bool:
        if sender != self.module or not isinstance(event, NewImageEvent):
            return False
        if self.vfs is None or not isinstance(self.vfs, VirtualFileSystem):
            return False
        try:
            product = await self.vfs.read_fits(event.filename)
        except ValueError as e:
            message = missing_root_message(e, event.filename, self.module)
            if message is None:
                raise
            log.error(message)
            self.labelImage.setText(message)
            return False
        except Exception:
            log.exception("Could not load %s.", event.filename)
            self.labelImage.setText(f"Could not load {event.filename}.")
            return False

        if self.isVisible():
            self.show_product(product, event.filename)
        else:
            # don't render while hidden, it blocks the event loop for a second or more; showEvent draws the latest one
            self._pending = (product, event.filename)
        return True

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        BaseWidget.showEvent(self, event)
        if self._pending is not None:
            # after the show has finished, not inside it
            QtCore.QTimer.singleShot(0, self._show_pending)

    def _show_pending(self) -> None:
        if self._pending is not None:
            product, filename = self._pending
            self._pending = None
            self.show_product(product, filename)

    def show_product(self, product: fits.HDUList, filename: str) -> None:
        """Show an overlay product, keeping the selected layer if the new product has it."""
        # a newer product than the one waiting for the next show
        self._pending = None
        self._product = product
        self._product_filename = filename
        self.labelImage.setText(filename.rsplit("/", 1)[-1])

        # layers of this product, in the order of LAYERS; the user's choice if there, otherwise the clouds (e.g.
        # extinction was picked at night, but the day product has no extinction)
        available = [layer.label for layer in LAYERS if layer.extension in product]
        chosen = self._chosen_layer
        if chosen is not None and (chosen == NO_LAYER or chosen in available):
            selected = chosen
        else:
            selected = available[0] if available else NO_LAYER
        self.comboLayer.blockSignals(True)
        self.comboLayer.clear()
        self.comboLayer.addItems([NO_LAYER, *available])
        self.comboLayer.setCurrentText(selected)
        self.comboLayer.blockSignals(False)

        self._set_layer(selected)
        self.imageView.display(product[0])

    def _set_layer(self, label: str) -> None:
        """Make ``label`` the only overlay, without redrawing."""
        self.imageView.clear_overlays(redraw=False)
        layer = next((layer for layer in LAYERS if layer.label == label), None)
        if layer is None or self._product is None or layer.extension not in self._product:
            return
        data = layer_data(layer, self._product[layer.extension].data)
        vmin, vmax = layer_range(layer, data)
        self.imageView.set_overlay(
            layer.extension,
            data,
            cmap=layer.cmap,
            vmin=vmin,
            vmax=vmax,
            alpha=self.sliderOpacity.value() / 100.0,
            label=layer.label,
            redraw=False,
        )

    @QtCore.Slot(str)  # type: ignore
    def _show_layer(self, label: str) -> None:
        self._chosen_layer = label
        if self._product is None:
            return
        self._set_layer(label)
        # set_overlay(redraw=False) above, so draw once here
        self.imageView.display(self._product[0])

    @QtCore.Slot(int)  # type: ignore
    def _set_opacity(self, value: int) -> None:
        overlays = self.imageView.overlays
        for name in overlays:
            self.imageView.set_overlay_alpha(name, value / 100.0)


def _percent(fraction: float | None) -> float | None:
    return None if fraction is None else 100.0 * fraction


__all__ = ["CloudCoverWidget"]
