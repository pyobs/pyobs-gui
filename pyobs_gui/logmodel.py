from typing import Any, List
from colour import Color  # type: ignore
from PySide6 import QtCore, QtGui  # type: ignore


class LogModel(QtCore.QAbstractTableModel):  # type: ignore
    def __init__(self, *args: Any):
        QtCore.QAbstractTableModel.__init__(self, *args)
        self._entries: List[Any] = []

    def rowCount(self, parent: Any = None, *args: Any, **kwargs: Any) -> int:
        return len(self._entries)

    def columnCount(self, parent: Any = None, *args: Any, **kwargs: Any) -> int:
        return 5

    def data(self, index: QtCore.QModelIndex | QtCore.QPersistentModelIndex, role: int = 0) -> Any:
        if role == QtCore.Qt.ItemDataRole.DisplayRole:
            # data to display
            d = self._entries[index.row()][index.column()]
            return d

        elif role == QtCore.Qt.ItemDataRole.ForegroundRole and index.column() == 2:
            # text colors for log level
            return {
                "INFO": QtGui.QColor("lime"),
                "WARNING": QtGui.QColor("orange"),
                "ERROR": QtGui.QColor("red"),
                "DEBUG": QtGui.QColor("blue"),
                "CRITICAL": QtGui.QColor("violet"),
            }[self._entries[index.row()][index.column()]]

        elif role == QtCore.Qt.ItemDataRole.ForegroundRole and index.column() == 1:
            # text colors for senders
            c = Color(pick_for=self._entries[index.row()][index.column()])
            return QtGui.QColor(c.hex)

        return None

    def headerData(self, section: int, orientation: Any, role: Any = None) -> Any:
        if role == QtCore.Qt.ItemDataRole.DisplayRole and orientation == QtCore.Qt.Orientation.Horizontal:
            return ["Time", "Source", "Level", "File", "Message"][section]
        return QtCore.QAbstractTableModel.headerData(self, section, orientation, role)

    @QtCore.Slot(list)  # type: ignore
    def add_entry(self, entry: Any) -> None:
        self.beginInsertRows(QtCore.QModelIndex(), len(self._entries), len(self._entries))
        self._entries.append(entry)
        self.endInsertRows()

    def clear(self) -> None:
        if not self._entries:
            return
        self.beginRemoveRows(QtCore.QModelIndex(), 0, len(self._entries) - 1)
        self._entries.clear()
        self.endRemoveRows()

    def to_text(self) -> str:
        """Whole log as tab-separated text, regardless of any active client filter."""
        return "\n".join("\t".join(str(c) for c in row) for row in self._entries)


class LogModelProxy(QtCore.QSortFilterProxyModel):  # type: ignore
    def __init__(self, *args: Any):
        QtCore.QSortFilterProxyModel.__init__(self, *args)
        self.setDynamicSortFilter(True)
        self.sort(0)
        self._filter_source: List[str] = []

    def filterAcceptsRow(self, row: int, parent: QtCore.QModelIndex) -> bool:
        # check sender
        index = self.sourceModel().index(row, 1, parent)
        sender = str(self.sourceModel().data(index, role=QtCore.Qt.ItemDataRole.DisplayRole))
        if sender in self._filter_source:
            return False

        # show it
        return True

    def filter_source(self, source: str, show: bool) -> None:
        if show and source in self._filter_source:
            self._begin_filter_change()
            self._filter_source.remove(source)
            self._end_filter_change()
        elif not show and source not in self._filter_source:
            self._begin_filter_change()
            self._filter_source.append(source)
            self._end_filter_change()

    def _begin_filter_change(self) -> None:
        # newer Qt deprecates invalidateFilter() in favour of begin/endFilterChange()
        if hasattr(self, "beginFilterChange"):
            self.beginFilterChange()

    def _end_filter_change(self) -> None:
        if hasattr(self, "endFilterChange"):
            self.endFilterChange()
        else:
            self.invalidateFilter()


__all__ = ["LogModel", "LogModelProxy"]
