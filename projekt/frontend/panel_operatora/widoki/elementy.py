from decimal import Decimal

from PySide6.QtCore import QDateTime, QSize, Qt, QTimeZone
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

WARSAW = QTimeZone(b"Europe/Warsaw")
STATUSES = {
    "ACTIVE": ("Aktywny", "green"),
    "USED": ("Wykorzystany", "neutral"),
    "EXPIRED": ("Wygasły", "amber"),
    "CANCELLED": ("Anulowany", "red"),
    "PAID": ("Zapłacono", "green"),
    "REFUNDED": ("Zwrócono", "amber"),
}

ICONS = {
    "brand": "M3 4h18v5a3 3 0 0 0 0 6v5H3v-5a3 3 0 0 0 0-6ZM7 12l2 2 4-5m3-5v16",
    "offers": "M3 3h9l9 9-9 9-9-9ZM8 7a1 1 0 1 0 0 2 1 1 0 1 0 0-2Z",
    "partners": "M15 20v-1a6 5 0 0 0-12 0v1M9 4a3.5 3.5 0 1 0 0 7 3.5 3.5 0 1 0 0-7ZM16 5a3 3 0 0 1 0 6m2 3q4 1 3 6",
    "vouchers": "M2 5h20v4a3 3 0 0 0 0 6v4H2v-4a3 3 0 0 0 0-6ZM15 5v2m0 4v2m0 4v2",
    "transactions": "M4 8h16l-4-4M20 16H4l4 4",
    "settlements": "M4 4v16h17M9 15v-4m5 4V5m5 10V8",
    "refresh": "M20 5v6h-6M4 19v-6h6M20 11a8 8 0 0 0-14-4M4 13a8 8 0 0 0 14 4",
    "add": "M5 12h14M12 5v14",
    "check": "M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18ZM8 12l3 3 5-6",
    "pause": "M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18ZM10 9v6m4-6v6",
    "logout": "M12 4H4v16h8M9 12h12l-4-4m4 4-4 4",
    "edit": "M4 20l5-1L21 7l-4-4L5 15ZM14 6l4 4",
    "download": "M12 3v12l-5-5m5 5 5-5M4 16v4h16v-4",
}


def icon(name, color="#175a50", size=18):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{size * 2}" height="{size * 2}" viewBox="0 0 24 24"><path d="{ICONS[name]}" stroke="{color}" stroke-width="1.9" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    image = QPixmap()
    image.loadFromData(svg.encode(), "SVG")
    image.setDevicePixelRatio(2)
    return QIcon(image)


def label(text="", style="", wrap=False):
    item = QLabel()
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setText(text)
    item.setWordWrap(wrap)
    item.setObjectName(style)
    return item


def button(text, slot, style="", symbol=""):
    item = QPushButton(text)
    item.setObjectName(style)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    item.clicked.connect(slot)
    if symbol:
        color = "#ffffff" if style in ("primary", "nav", "logout") else "#175a50"
        item.setIcon(icon(symbol, color))
        item.setIconSize(QSize(18, 18))
    return item


def money(value):
    return f"{Decimal(value):,.2f}".replace(",", " ").replace(".", ",") + " zł"


def moment(value):
    time = QDateTime.fromString(value, Qt.DateFormat.ISODateWithMs)
    return time.toTimeZone(WARSAW).toString("dd.MM.yyyy  HH:mm")


class Summary(QFrame):
    _styles = (("mint", "#11594f"), ("sand", "#9a5720"), ("blue", "#3e627d"))

    def __init__(self, items):
        super().__init__()
        self.values = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        for (caption, symbol), (tone, color) in zip(items, self._styles, strict=True):
            tile = QFrame()
            tile.setObjectName("box")
            line = QHBoxLayout(tile)
            line.setContentsMargins(18, 16, 18, 16)
            column = QVBoxLayout()
            column.setSpacing(3)
            column.addWidget(label(caption, "muted"))
            value = label("", "number")
            self.values.append(value)
            column.addWidget(value)
            line.addLayout(column, 1)
            mark = label("", tone)
            mark.setFixedSize(40, 40)
            mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
            mark.setPixmap(icon(symbol, color, 22).pixmap(22, 22))
            line.addWidget(mark)
            layout.addWidget(tile, 1)

    def set_values(self, values):
        for field, value in zip(self.values, values, strict=True):
            field.setText(str(value))
        self.show()


class Table(QTableWidget):
    def __init__(self, columns, stretch=0):
        super().__init__(0, len(columns))
        self.setHorizontalHeaderLabels(columns)
        header = self.horizontalHeader()
        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setMinimumSectionSize(65)
        header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
        header.setHighlightSections(False)
        header.setFixedHeight(39)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(57)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

    def sizeHint(self):  # noqa: N802 - Qt
        return QSize(
            600, self.horizontalHeader().height() + self.verticalHeader().length()
        )

    def populate(self, rows):
        self.setRowCount(0)
        self.setRowCount(len(rows))
        for index, row in enumerate(rows):
            for col, value in enumerate(row):
                if isinstance(value, tuple):
                    text, tone = value
                    widget = QWidget()
                    widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                    layout = QHBoxLayout(widget)
                    layout.setContentsMargins(0, 0, 0, 0)
                    badge = label(text, tone)
                    layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
                    layout.addStretch()
                    self.setCellWidget(index, col, widget)
                    cell = QTableWidgetItem()
                    cell.setSizeHint(QSize(badge.sizeHint().width() + 20, 44))
                    cell.setData(Qt.ItemDataRole.AccessibleTextRole, text)
                else:
                    cell = QTableWidgetItem(str(value))
                    cell.setToolTip(str(value))
                    if col == 0:
                        font = cell.font()
                        font.setBold(True)
                        cell.setFont(font)
                self.setItem(index, col, cell)
        if rows:
            self.selectRow(0)
        self.updateGeometry()
