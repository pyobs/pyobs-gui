from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
from astropy.io import fits

from pyobs.events import NewImageEvent
from pyobs.interfaces import CloudCoverState, ICloudCover
from pyobs.utils.time import Time
from pyobs.vfs import VirtualFileSystem

from pyobs_gui.cloudcoverwidget import (
    LAYERS,
    NO_LAYER,
    CloudCoverWidget,
    format_age,
    layer_data,
    layer_range,
)


def _product(night: bool = True) -> fits.HDUList:
    """An overlay product as pyobs-allsky-cloudcover writes it: uint8 RGB frame plus maps."""
    rgb = np.full((3, 30, 40), 100, dtype=np.uint8)
    clouds = np.zeros((30, 40), dtype=np.float32)
    clouds[:, 20:] = 1.0
    clouds[:2] = np.nan
    hdus = [fits.PrimaryHDU(rgb), fits.ImageHDU(clouds, name="CLOUDS")]
    if night:
        hdus.append(fits.ImageHDU(np.full((30, 40), 0.4, dtype=np.float32), name="EXTINCTION"))
        hdus.append(fits.ImageHDU(np.linspace(3, 6, 1200, dtype=np.float32).reshape(30, 40), name="LIMMAG"))
    return fits.HDUList(hdus)


def _widget() -> CloudCoverWidget:
    widget = CloudCoverWidget()
    widget.modules = ["cloudcover"]
    return widget


def test_format_age() -> None:
    now = Time("2026-12-01T12:00:00")
    assert format_age(None, now) == ""
    assert format_age(Time("2026-12-01T11:59:30"), now) == "30 s ago"
    assert format_age(Time("2026-12-01T11:50:00"), now) == "10 min ago"
    assert format_age(Time("2026-12-01T07:00:00"), now) == "5 h ago"


def test_layer_data_and_range() -> None:
    clouds, extinction, limmag = LAYERS
    data = layer_data(clouds, np.array([0.0, 1.0, np.nan]))
    # clear pixels are transparent, so the frame isn't tinted
    assert np.isnan(data[0]) and data[1] == 1.0 and np.isnan(data[2])
    assert layer_range(clouds, data) == (0.0, 1.0)
    assert layer_range(extinction, np.array([5.0])) == (0.0, 2.0)

    lo, hi = layer_range(limmag, np.linspace(0, 100, 101))
    assert lo == pytest.approx(2.0) and hi == pytest.approx(98.0)
    assert layer_range(limmag, np.array([np.nan])) == (None, None)


def test_state_labels(qapp) -> None:
    widget = _widget()

    # the placeholder before the first result
    widget._on_state(CloudCoverState())
    widget.update_state()
    assert widget._labels["pipeline"].text() == "no result yet"
    assert widget._labels["total"].text() == "N/A"
    assert widget._labels["age"].text() == ""

    widget._on_state(
        CloudCoverState(
            total=0.25,
            zenith=None,
            extinction=0.31,
            limiting_magnitude=5.4,
            pipeline="night",
            obs_time=Time("2026-12-01T03:00:00"),
        )
    )
    widget.update_state()
    assert widget._labels["total"].text() == "25 %"
    assert widget._labels["zenith"].text() == "N/A"
    assert widget._labels["extinction"].text() == "0.31 mag"
    assert widget._labels["limiting_magnitude"].text() == "5.4 mag"
    assert widget._labels["pipeline"].text() == "night"
    assert widget._labels["obs_time"].text() == "2026-12-01 03:00:00 UT"
    assert widget._labels["age"].text().endswith("ago")


def test_first_product_shows_clouds(qapp) -> None:
    widget = _widget()
    widget.show_product(_product(), "/cache/cloudcover-1.fits")

    items = [widget.comboLayer.itemText(i) for i in range(widget.comboLayer.count())]
    assert items == [NO_LAYER, "Clouds", "Extinction [mag]", "Lim. magnitude [mag]"]
    assert widget.comboLayer.currentText() == "Clouds"
    assert list(widget.imageView.overlays) == ["CLOUDS"]
    assert widget.labelImage.text() == "cloudcover-1.fits"
    # the frame is drawn, with one overlay on top
    assert len(widget.imageView.ax.get_images()) == 2


def test_layer_choice_is_kept_and_falls_back(qapp) -> None:
    widget = _widget()
    widget.show_product(_product(), "/cache/a.fits")
    widget.comboLayer.setCurrentText("Extinction [mag]")
    assert list(widget.imageView.overlays) == ["EXTINCTION"]

    # the day product has no extinction: clouds until it's back
    widget.show_product(_product(night=False), "/cache/b.fits")
    assert widget.comboLayer.currentText() == "Clouds"
    widget.show_product(_product(), "/cache/c.fits")
    assert widget.comboLayer.currentText() == "Extinction [mag]"

    # no overlay stays no overlay
    widget.comboLayer.setCurrentText(NO_LAYER)
    assert widget.imageView.overlays == {}
    widget.show_product(_product(), "/cache/d.fits")
    assert widget.comboLayer.currentText() == NO_LAYER
    assert widget.imageView.overlays == {}


def test_opacity(qapp) -> None:
    widget = _widget()
    widget.show_product(_product(), "/cache/a.fits")
    widget.sliderOpacity.setValue(80)
    assert widget.imageView.overlays["CLOUDS"].alpha == pytest.approx(0.8)

    # and the next product keeps it
    widget.show_product(_product(), "/cache/b.fits")
    assert widget.imageView.overlays["CLOUDS"].alpha == pytest.approx(0.8)


@pytest.mark.asyncio
async def test_new_image_event(qapp) -> None:
    widget = _widget()
    vfs = MagicMock(spec=VirtualFileSystem)
    vfs.read_fits = AsyncMock(return_value=_product())
    widget.vfs = vfs

    # other modules' images are ignored
    assert await widget._on_new_image(NewImageEvent("/cache/x.fits"), "allskycam") is False
    vfs.read_fits.assert_not_awaited()

    with patch.object(widget, "isVisible", return_value=True):
        assert await widget._on_new_image(NewImageEvent("/cache/cloudcover-1.fits"), "cloudcover") is True
    vfs.read_fits.assert_awaited_once_with("/cache/cloudcover-1.fits")
    assert widget.comboLayer.currentText() == "Clouds"


@pytest.mark.asyncio
async def test_new_image_while_hidden_drawn_on_show(qapp) -> None:
    widget = _widget()
    vfs = MagicMock(spec=VirtualFileSystem)
    vfs.read_fits = AsyncMock(side_effect=[_product(), _product(night=False)])
    widget.vfs = vfs

    # hidden: nothing is drawn, only the latest product is kept
    assert await widget._on_new_image(NewImageEvent("/cache/a.fits"), "cloudcover") is True
    assert await widget._on_new_image(NewImageEvent("/cache/b.fits"), "cloudcover") is True
    assert widget.imageView.ax.get_images() == []
    assert widget._pending is not None and widget._pending[1] == "/cache/b.fits"

    widget._show_pending()
    assert widget.labelImage.text() == "b.fits"
    assert widget._pending is None


def test_newer_product_replaces_pending(qapp) -> None:
    widget = _widget()
    widget._pending = (_product(), "/cache/old.fits")
    widget.show_product(_product(), "/cache/new.fits")

    # the older one, waiting for the next show, must not overwrite the newer one
    widget._show_pending()
    assert widget.labelImage.text() == "new.fits"


@pytest.mark.asyncio
async def test_new_image_load_failure(qapp) -> None:
    widget = _widget()
    vfs = MagicMock(spec=VirtualFileSystem)
    vfs.read_fits = AsyncMock(side_effect=OSError("gone"))
    widget.vfs = vfs
    assert await widget._on_new_image(NewImageEvent("/cache/cloudcover-1.fits"), "cloudcover") is False
    assert "Could not load" in widget.labelImage.text()


@pytest.mark.asyncio
async def test_init_subscribes_state(qapp) -> None:
    widget = _widget()
    comm = MagicMock()
    comm.subscribe_state = AsyncMock()
    widget._comm = comm
    await widget._init()
    comm.subscribe_state.assert_awaited_once_with("cloudcover", ICloudCover, widget._on_state)
