from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import ClassVar
from uuid import uuid4

from PySide6.QtCore import QDateTime, QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from .dialogi import (
    MarkupDialog,
    OfferDialog,
    PackageDialog,
    show_history,
    show_transaction,
)
from .elementy import STATUSES, WARSAW, Summary, Table, button, label, moment, money


class Page(QWidget):
    partner_filter = False
    monthly = False
    stretch = 0
    choices: ClassVar[dict[str, str]] = {}
    row_action = ""
    row_icon = ""
    filter_label = ""

    def __init__(self, host):
        super().__init__()
        self.host = host
        self.api = host.api
        self.rows = []
        self.visible_rows = []
        self.row_buttons = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 26)
        layout.setSpacing(22)
        title = QVBoxLayout()
        title.setSpacing(5)
        title.addWidget(label(self.title, "title"))
        title.addWidget(label(self.subtitle, "muted", True))
        self.top = QHBoxLayout()
        self.top.setSpacing(10)
        self.top.addLayout(title, 1)
        self.top.addWidget(button("Odśwież", self.refresh, "", "refresh"))
        layout.addLayout(self.top)
        self.summary = Summary(self.summary_items)
        layout.addWidget(self.summary)
        box = QFrame()
        box.setObjectName("box")
        sheet = QVBoxLayout(box)
        sheet.setContentsMargins(1, 1, 1, 1)
        sheet.setSpacing(0)
        sheet.addLayout(self._filters())
        self.table = Table(self.columns, self.stretch)
        self.table.itemSelectionChanged.connect(self.selection_changed)
        sheet.addWidget(self.table)
        self.empty = label("", "muted", True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setFixedHeight(110)
        sheet.addWidget(self.empty)
        if self.row_action:
            footer = QHBoxLayout()
            footer.setContentsMargins(18, 12, 16, 12)
            footer.addWidget(label(self.hint, "muted", True), 1)
            self.action = button(self.row_action, self.open_row, "", self.row_icon)
            self.row_buttons.append(self.action)
            self.table.cellDoubleClicked.connect(self.open_row)
            footer.addWidget(self.action)
            sheet.addLayout(footer)
        layout.addWidget(box)
        layout.addStretch()

    def _filters(self):
        filters = QHBoxLayout()
        filters.setContentsMargins(16, 16, 16, 16)
        filters.setSpacing(10)
        if self.monthly:
            self.period = QDateEdit(
                QDateTime.currentDateTimeUtc().toTimeZone(WARSAW).date()
            )
            self.period.setLocale(self.host.locale())
            self.period.setDisplayFormat("MM.yyyy")
            self.period.setAccessibleName("Miesiąc")
            self.period.setKeyboardTracking(False)
            self.period.dateChanged.connect(self.refresh)
            filters.addWidget(label("Miesiąc", "field"))
            filters.addWidget(self.period)
        if self.partner_filter:
            self.partner = QComboBox()
            self.partner.setAccessibleName("Partner")
            self.partner.setMaximumWidth(260)
            self.partner.currentIndexChanged.connect(self.apply_filters)
            filters.addWidget(self.partner)
        if self.choices:
            self.choice = QComboBox()
            self.choice.setAccessibleName(next(iter(self.choices.values())))
            for key, name in self.choices.items():
                self.choice.addItem(name, key)
            self.choice.currentIndexChanged.connect(self.apply_filters)
            filters.addWidget(self.choice)
        if self.filter_label:
            filters.addWidget(label(self.filter_label, "field"))
        filters.addStretch()
        self.count = label("", "muted")
        filters.addWidget(self.count)
        return filters

    def clear(self):
        self.rows = []
        self.visible_rows = []
        self.table.clearSelection()
        self.table.setRowCount(0)
        self.table.hide()
        self.summary.hide()
        self.count.clear()
        self.empty.show()
        self.empty.setText(
            "Brak aktualnych danych. Wybierz „Odśwież”, aby pobrać listę."
        )
        self.selection_changed()

    def current_month(self):
        return self.period.date().toString("yyyy-MM") if self.monthly else None

    def refresh(self, _result=None):
        self.clear()
        load = partial(self.api.overview, self.resource, self.current_month())
        self.host.run(load, self.loaded)

    def loaded(self, result):
        partners, self.rows = result
        if self.partner_filter:
            self.names = {p["id"]: p["name"] for p in partners}
            previous = self.partner.currentData()
            with QSignalBlocker(self.partner):
                self.partner.clear()
                self.partner.addItem("Wszyscy partnerzy")
                for key, name in self.names.items():
                    self.partner.addItem(name, key)
                self.partner.setCurrentIndex(max(0, self.partner.findData(previous)))
        self.apply_filters()

    def apply_filters(self):
        partner = self.partner.currentData() if self.partner_filter else None
        choice = self.choice.currentData() if self.choices else None
        rows = self.rows
        if partner:
            rows = [row for row in rows if self.matches_partner(row, partner)]
        if choice:
            rows = [row for row in rows if row[self.choice_key] == choice]
        self.visible_rows = rows
        self.show_count()
        self.table.populate([self.cells(row) for row in rows])
        self.table.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        self.empty.setText(
            "Brak pozycji dla wybranych filtrów."
            if self.rows
            else "Brak danych do wyświetlenia."
        )
        self.summary.set_values(self.metrics(rows))
        self.selection_changed()

    def show_count(self):
        self.count.setText(f"Liczba pozycji  ·  {len(self.visible_rows)}")

    def show_loading(self):
        self.count.setText("Łączenie z API…")
        if not self.rows:
            self.empty.setText("Pobieranie danych…")

    @staticmethod
    def matches_partner(row, partner_id):
        return row["partner_id"] == partner_id

    def selection_changed(self):
        selected = self.table.currentRow() >= 0 and bool(self.table.selectedItems())
        for item in self.row_buttons:
            item.setEnabled(selected)

    def selected(self):
        return self.visible_rows[self.table.currentRow()]


class OffersPage(Page):
    resource = "offers"
    title = "Oferty"
    subtitle = "Zarządzaj sprzedażą voucherów i pakietów."
    columns = ("Oferta", "Partner", "Ważność", "Limit użyć", "Cena", "Sprzedaż")
    summary_items = (
        ("Oferty", "offers"),
        ("W sprzedaży", "check"),
        ("Poza sprzedażą", "pause"),
    )
    partner_filter = True
    choice_key = "kind"
    choices: ClassVar[dict[str, str]] = {
        "": "Wszystkie rodzaje",
        "SINGLE": "Pojedyncze",
        "PACKAGE": "Pakiety",
    }
    row_icon = "edit"
    row_action = "Edytuj ofertę"
    hint = "Zmiany dotyczą tylko nowych zakupów."

    def __init__(self, host):
        super().__init__(host)
        self.top.addWidget(button("Nowy pakiet", self.create_package, "primary", "add"))

    @staticmethod
    def matches_partner(row, partner_id):
        return any(part["partner_id"] == partner_id for part in row["components"])

    @staticmethod
    def metrics(rows):
        active = sum(row["available"] for row in rows)
        return len(rows), active, len(rows) - active

    def cells(self, row):
        status = (
            ("W sprzedaży", "green") if row["available"] else ("Niedostępna", "amber")
        )
        if not row["enabled"]:
            status = ("Wyłączona", "neutral")
        if row["kind"] == "PACKAGE":
            terms = ("Pakiet", "wg usług", "wg usług")
        else:
            part = row["components"][0]
            days = part["validity_days"]
            terms = (
                part["partner_name"],
                "1 dzień" if days == 1 else f"{days} dni",
                part["max_uses"],
            )
        return row["name"], *terms, money(row["price"]), status

    def open_row(self):
        row = self.selected()
        dialog = OfferDialog(self, row)
        if dialog.exec() and (changes := dialog.changes()):
            self.host.run(
                partial(self.api.change_offer, row["id"], changes), self.refresh
            )

    def create_package(self):
        options = [r for r in self.rows if r["kind"] == "SINGLE" and r["available"]]
        if len(options) < 2:
            QMessageBox.information(
                self,
                "Nowy pakiet",
                "Potrzebne są co najmniej dwie dostępne oferty pojedyncze.",
            )
            return
        dialog = PackageDialog(self, options)
        if dialog.exec():
            self.host.run(
                partial(self.api.create_package, dialog.payload, str(uuid4())),
                self.package_created,
            )

    def package_created(self, _offer):
        with QSignalBlocker(self.partner), QSignalBlocker(self.choice):
            self.partner.setCurrentIndex(0)
            self.choice.setCurrentIndex(0)
        self.refresh()


class PartnersPage(Page):
    resource = "partners"
    title = "Partnerzy"
    subtitle = "Ustaw marżę i pobierz najnowsze oferty partnera."
    columns = ("Partner", "Źródło katalogu", "Marża", "Konto")
    summary_items = (
        ("Partnerzy", "partners"),
        ("Aktywne konta", "check"),
        ("Źródła API", "refresh"),
    )
    filter_label = "Katalogi partnerów"
    sources: ClassVar[dict[str, str]] = {"MOCK": "Dane lokalne", "API": "API partnera"}
    row_icon = "edit"
    row_action = "Zmień marżę"
    hint = "Synchronizacja dotyczy wybranego partnera."

    def __init__(self, host):
        super().__init__(host)
        sync_button = button("Synchronizuj", self.sync, "primary", "refresh")
        self.top.addWidget(sync_button)
        self.row_buttons.append(sync_button)

    @staticmethod
    def metrics(rows):
        return (
            len(rows),
            sum(row["active"] for row in rows),
            sum(row["mode"] == "API" for row in rows),
        )

    def cells(self, row):
        status = ("Aktywne", "green") if row["active"] else ("Nieaktywne", "neutral")
        return (
            row["name"],
            self.sources[row["mode"]],
            row["markup_percent"].replace(".", ",") + "%",
            status,
        )

    def open_row(self):
        partner = self.selected()
        dialog = MarkupDialog(self, partner)
        if dialog.exec():
            percent = f"{dialog.percent.value():.2f}"
            if percent != partner["markup_percent"]:
                self.host.run(
                    partial(self.api.change_markup, partner["id"], percent),
                    self.refresh,
                )

    def sync(self):
        partner = self.selected()
        if (
            QMessageBox.question(
                self,
                "Synchronizacja",
                f"Pobrać katalog partnera „{partner['name']}” i zaktualizować oferty?",
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.host.run(
                partial(self.api.sync, partner["id"], str(uuid4())), self.synced
            )

    def synced(self, data):
        source = self.sources[data["mode"]]
        QMessageBox.information(
            self,
            "Zaktualizowano katalog",
            f"Źródło  ·  {source}\nDodane  ·  {data['created']}\nZmienione  ·  {data['updated']}\nWycofane  ·  {data['withdrawn']}",
        )
        self.refresh()


class VouchersPage(Page):
    resource = "vouchers"
    title = "Vouchery"
    subtitle = "Sprawdź ważność kodów i historię potwierdzonych użyć."
    columns = ("Kod", "Usługa", "Partner", "Użycia", "Ważny do", "Status")
    summary_items = (
        ("Kody", "vouchers"),
        ("Aktywne", "check"),
        ("Potwierdzone użycia", "transactions"),
    )
    stretch = 1
    partner_filter = True
    choice_key = "status"
    choices: ClassVar[dict[str, str]] = {
        "": "Wszystkie statusy",
        **{k: STATUSES[k][0] for k in ("ACTIVE", "USED", "EXPIRED", "CANCELLED")},
    }
    row_action = "Historia użyć"
    hint = "Licznik pokazuje wykorzystane wejścia i limit kodu."

    @staticmethod
    def metrics(rows):
        return (
            len(rows),
            sum(row["status"] == "ACTIVE" for row in rows),
            sum(row["used_count"] for row in rows),
        )

    def cells(self, row):
        return (
            row["code"],
            row["name"],
            self.names[row["partner_id"]],
            f"{row['used_count']} / {row['max_uses']}",
            moment(row["expires_at"]),
            STATUSES[row["status"]],
        )

    def open_row(self):
        row = self.selected()
        self.host.run(
            partial(self.api.redemptions, row["code"]), partial(show_history, self, row)
        )


class TransactionsPage(Page):
    resource = "transactions"
    title = "Transakcje"
    subtitle = (
        "Zakupy według miesiąca sprzedaży, z uwzględnieniem późniejszych zwrotów."
    )
    columns = ("Numer", "Oferta", "Zakup", "Kanał", "Kwota", "Status")
    summary_items = (
        ("Zakupy", "transactions"),
        ("Opłacone", "check"),
        ("Zwrócone", "refresh"),
    )
    stretch = 1
    monthly = True
    row_action = "Szczegóły transakcji"
    hint = "Szczegóły zawierają kody i kwoty z chwili zakupu."

    @staticmethod
    def metrics(rows):
        paid = sum(row["status"] == "PAID" for row in rows)
        return len(rows), paid, len(rows) - paid

    def cells(self, row):
        return (
            row["transaction_id"],
            row["name"],
            moment(row["purchased_at"]),
            "WWW" if row["channel"] == "WWW" else "Na miejscu",
            money(row["total_paid"]),
            STATUSES[row["status"]],
        )

    def open_row(self):
        self.host.run(
            partial(self.api.transaction, self.selected()["transaction_id"]),
            partial(show_transaction, self),
        )


class SettlementsPage(Page):
    resource = "settlements"
    title = "Rozliczenia"
    subtitle = "Sprzedaż i zwroty przypisane do miesiąca wykonania operacji."
    columns = ("Partner", "Sprzedaż", "Zwroty", "Saldo partnera", "Marża")
    summary_items = (
        ("Sprzedaż", "transactions"),
        ("Zwroty", "refresh"),
        ("Marża", "settlements"),
    )
    partner_filter = True
    monthly = True

    def __init__(self, host):
        super().__init__(host)
        self.top.addWidget(button("Eksportuj CSV", self.export, "primary", "download"))

    @staticmethod
    def metrics(rows):
        return tuple(
            money(sum(Decimal(row[key]) for row in rows))
            for key in ("sales", "refunds", "markup_net")
        )

    def cells(self, row):
        return (
            self.names[row["partner_id"]],
            *(
                money(row[key])
                for key in ("sales", "refunds", "partner_net", "markup_net")
            ),
        )

    def export(self):
        month = self.current_month()
        path, _ = QFileDialog.getSaveFileName(
            self, "Eksportuj rozliczenia", f"rozliczenia_{month}.csv", "CSV (*.csv)"
        )
        if path:
            self.host.run(
                partial(self.api.export, month, self.partner.currentData()),
                partial(self.write_file, path),
            )

    def write_file(self, path, data):
        try:
            Path(path).write_bytes(data)
        except OSError:
            QMessageBox.warning(
                self,
                "Eksport CSV",
                "Nie udało się zapisać pliku. Sprawdź folder i dostęp do pliku.",
            )
