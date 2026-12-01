from __future__ import annotations

import logging
import os
from typing import Any, TYPE_CHECKING
import numpy as np
from PySide6 import QtWidgets, QtCore, QtGui  # type: ignore

os.environ["QT_API"] = "PySide6"
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT  # pyrefly: ignore [missing-module-attribute]
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from qfitswidget import QFitsWidget  # type: ignore

from pyobs.events import NewImageEvent, NewSpectrumEvent, Event
from pyobs.interfaces import IData, ISpectrograph
from pyobs.vfs import VirtualFileSystem
from .base import BaseWidget, missing_root_message
from .utils import QAsyncMessageBox
from .qt.datadisplaywidget_ui import Ui_DataDisplayWidget

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from astropy.io import fits

log = logging.getLogger(__name__)


class DataDisplayWidget(BaseWidget, Ui_DataDisplayWidget):
    signal_update_gui = QtCore.Signal()

    def __init__(self, parent: Any, **kwargs: Any):
        BaseWidget.__init__(self, **kwargs)
        self.setupUi(self)  # type: ignore

        # variables
        self.new_data = False
        self.data_filename: str | None = None
        self.data: fits.HDUList | None = None
        self.imageLayout: QtWidgets.QVBoxLayout | None = None
        self.imageView: QFitsWidget | None = None
        self.figure: Figure | None = None
        self.ax: Axes | None = None
        self.canvas: FigureCanvas | None = None
        self.plotTools: NavigationToolbar2QT | None = None
        self.is_spectrograph = False
        # roots already reported to the user, so a stream of images doesn't open one box each
        self._reported_roots: set[str] = set()

        # before first update, disable mys
        self.setEnabled(False)

        # set headers for fits header tab
        self.tableFitsHeader.setColumnCount(3)
        self.tableFitsHeader.setHorizontalHeaderLabels(["Key", "Value", "Comment"])

        # connect signals
        self.signal_update_gui.connect(self.update_gui)
        self.checkAutoSave.stateChanged.connect(lambda x: self.textAutoSavePath.setEnabled(x))
        self.butAutoSave.clicked.connect(self.select_autosave_path)
        self.butSaveTo.clicked.connect(self.save_data)

    async def open(self, **kwargs: Any) -> None:  # type: ignore
        """Open module."""
        await BaseWidget.open(self, **kwargs)

        # add image panel
        self.imageLayout = QtWidgets.QVBoxLayout(self.tabImage)
        if await self.comm.has_proxy(self.module, ISpectrograph):
            self.is_spectrograph = True
            # built via the plain OO Figure API, not pyplot: see comment in acquisitionwidget.py
            # for why (avoids a several-second first-use event-loop stall)
            self.figure = Figure()
            self.ax = self.figure.add_subplot()
            self.canvas = FigureCanvas(self.figure)
            self.plotTools = NavigationToolbar2QT(self.canvas, self.tabImage)
            self.imageLayout.addWidget(self.plotTools)
            self.imageLayout.addWidget(self.canvas)
        elif await self.comm.has_proxy(self.module, IData):
            self.imageView = QFitsWidget()
            self.imageLayout.addWidget(self.imageView)
        else:
            raise ValueError("Unknown type")

        # subscribe to events
        await self.register_event(NewImageEvent, self._on_new_data)
        await self.register_event(NewSpectrumEvent, self._on_new_data)

    async def grab_data(self, broadcast: bool) -> None:
        """Grab data."""
        module = self.module

        # expose
        async with self.comm.proxy(module, IData) as proxy:
            filename = await proxy.grab_data(broadcast=broadcast)

        # if we're not broadcasting the filename, we need to signal it manually
        if not broadcast:
            if await self.comm.has_proxy(module, ISpectrograph):
                await self._on_new_data(NewSpectrumEvent(filename), module)
            else:
                await self._on_new_data(NewImageEvent(filename, None), module)

        # signal GUI update
        self.signal_update_gui.emit()

    async def _report_missing_root(self, path: str, message: str) -> None:
        """Log every time, but open the message box only once per root."""
        log.error(message)
        root = VirtualFileSystem.split_root(path)[0]
        if root in self._reported_roots:
            return
        self._reported_roots.add(root)
        await QAsyncMessageBox.warning(self, "VFS root not configured", message)

    def plot(self) -> None:
        """Show data."""
        if self.data is None:
            return

        if self.is_spectrograph:
            self._plot_spectrum()
        elif self.imageView is not None:
            self.imageView.display(self.data[0])

    def _plot_spectrum(self) -> None:
        """Plot spectrum."""
        if self.data is None:
            return

        # get shortcuts
        hdr = self.data[0].header
        data = self.data[0].data

        # build wavelength array
        wave = np.arange(hdr["CRVAL1"], hdr["CRVAL1"] + hdr["CDELT1"] * hdr["NAXIS1"], hdr["CDELT1"])

        # plot it
        if self.figure is not None and self.ax is not None and self.canvas is not None:
            self.figure.delaxes(self.ax)
            self.ax = self.figure.add_subplot(111)
            self.ax.plot(wave, data)
            self.canvas.draw()

    def update_gui(self) -> None:
        """Update the GUI."""

        # enable myself
        self.setEnabled(True)

        # don't render while hidden (another page is shown), it blocks the event loop for a second or more on large
        # frames; new_data stays set and showEvent draws it
        if not self.isVisible():
            return

        # trigger image update
        if self.new_data and self.data_filename is not None:
            # set filename
            self.tabWidget.setTabText(0, os.path.basename(self.data_filename))

            # plot image
            self.plot()

            # set fits headers
            self.show_fits_headers()

            # reset
            self.new_data = False

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        BaseWidget.showEvent(self, event)
        if self.new_data:
            # after the show has finished, not inside it
            QtCore.QTimer.singleShot(0, self.update_gui)

    def show_fits_headers(self) -> None:
        if self.data is None:
            return

        # get all header cards
        headers = {}
        for card in self.data[0].header.cards:
            headers[card.keyword] = (card.value, card.comment)

        # prepare table
        self.tableFitsHeader.setRowCount(len(headers))

        # set headers
        for i, key in enumerate(sorted(headers.keys())):
            self.tableFitsHeader.setItem(i, 0, QtWidgets.QTableWidgetItem(key))
            self.tableFitsHeader.setItem(i, 1, QtWidgets.QTableWidgetItem(str(headers[key][0])))
            self.tableFitsHeader.setItem(i, 2, QtWidgets.QTableWidgetItem(headers[key][1]))

        # adjust column widths
        self.tableFitsHeader.resizeColumnToContents(0)
        self.tableFitsHeader.resizeColumnToContents(1)

    async def _on_new_data(self, event: Event, sender: str) -> bool:
        """Called when new image is ready.

        Args:
            event: Status change event.
            sender: Name of sender.
        """

        # ignore events from wrong sender
        if sender != self.module:
            return False

        # wrong type
        if not isinstance(event, NewImageEvent) and not isinstance(event, NewSpectrumEvent):
            return False

        # don't update?
        if not self.checkAutoUpdate.isChecked():
            return False

        # autosave?
        autosave = self.textAutoSavePath.text() if self.checkAutoSave.isChecked() else None

        # download data
        if self.vfs is None or not isinstance(self.vfs, VirtualFileSystem):
            return False
        try:
            data = await self.vfs.read_fits(event.filename)
        except ValueError as e:
            message = missing_root_message(e, event.filename, self.module)
            if message is None:
                raise
            await self._report_missing_root(event.filename, message)
            return False

        # auto save?
        if autosave is not None:
            # get path and check
            if not os.path.exists(autosave):
                log.warning("Invalid path for auto-saving.")

            else:
                # save image
                filename = os.path.join(
                    autosave,
                    os.path.basename(event.filename.replace(".fits.gz", ".fits")),
                )
                log.info("Saving image as %s...", filename)
                data.writeto(filename, overwrite=True)

        # store image and filename
        self.data = data
        self.data_filename = event.filename
        self.new_data = True

        # show image
        self.update_gui()

        # finish
        return True

    @QtCore.Slot()  # type: ignore
    def select_autosave_path(self) -> None:
        """Select path for auto-saving."""

        # ask for path
        path = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Directory")

        # set it
        if path:
            self.textAutoSavePath.setText(path)
        else:
            self.textAutoSavePath.clear()

    @QtCore.Slot()  # type: ignore
    def save_data(self) -> None:
        """Save image."""

        # no image?
        if self.data is None or self.data_filename is None:
            return

        # get initial filename
        init_filename = os.path.basename(self.data_filename).replace(".fits.gz", ".fits")

        # ask for filename
        filename, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save image", init_filename, "FITS Files (*.fits *.fits.gz)"
        )

        # save
        if filename:
            self.data.writeto(filename, overwrite=True)
