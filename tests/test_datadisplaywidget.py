from unittest.mock import patch

import numpy as np
from astropy.io import fits

from pyobs_gui.datadisplaywidget import DataDisplayWidget


def _widget() -> DataDisplayWidget:
    widget = DataDisplayWidget(None)
    widget.modules = ["cam"]
    widget.data = fits.HDUList([fits.PrimaryHDU(np.ones((10, 10)))])
    widget.data_filename = "/cache/a.fits"
    widget.new_data = True
    return widget


def test_hidden_does_not_draw(qapp) -> None:
    # drawing blocks the event loop, so a hidden widget keeps the data for its next show
    widget = _widget()
    with patch.object(widget, "plot") as plot:
        widget.update_gui()
    plot.assert_not_called()
    assert widget.new_data
    assert widget.isEnabled()


def test_visible_draws(qapp) -> None:
    widget = _widget()
    with patch.object(widget, "isVisible", return_value=True), patch.object(widget, "plot") as plot:
        widget.update_gui()
    plot.assert_called_once()
    assert not widget.new_data
