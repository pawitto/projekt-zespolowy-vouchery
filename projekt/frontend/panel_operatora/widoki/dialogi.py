from decimal import Decimal

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
)

from .elementy import STATUSES, Table, button, label, moment, money


class Dialog(QDialog):
    def __init__(self, parent, title, description):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(26, 24, 26, 24)
        self.body.setSpacing(14)
        self.body.addWidget(label(title, "heading"))
        self.body.addWidget(label(description, "muted", True))

    def add_buttons(self, save=""):
        row = QHBoxLayout()
        row.addStretch()
        if save:
            row.addWidget(button("Anuluj", self.reject))
            self.save = button(save, self.accept, "primary")
            self.save.setDefault(True)
            row.addWidget(self.save)
        else:
            row.addWidget(button("Zamknij", self.accept, "primary"))
        self.body.addLayout(row)

    def table(self, headers, rows, stretch=0):
        table = Table(headers, stretch)
        table.populate(rows)
        table.setMinimumHeight(124)
        self.body.addWidget(table)
        self.resize(820, 390)


class MarkupDialog(Dialog):
    def __init__(self, parent, partner):
        super().__init__(parent, "Zmień marżę", partner["name"])
        self.percent = QDoubleSpinBox()
        self.percent.setRange(0, 9999999.99)
        self.percent.setSuffix(" %")
        self.percent.setValue(float(partner["markup_percent"]))
        self.body.addWidget(self.percent)
        self.body.addWidget(
            label(
                "Stawka jest liczona od ceny bazowej partnera. Zmiana dotyczy tylko nowych zakupów.",
                "muted",
                True,
            )
        )
        self.add_buttons("Zapisz")


class OfferDialog(Dialog):
    def __init__(self, parent, offer):
        super().__init__(
            parent, "Edytuj ofertę", offer["name"] + "  ·  " + money(offer["price"])
        )
        self.enabled = QCheckBox("Włącz sprzedaż")
        self.enabled.setChecked(offer["enabled"])
        self.body.addWidget(self.enabled)
        self.fields = {}
        if offer["kind"] == "SINGLE":
            form = QFormLayout()
            for field, title, maximum in [
                ("validity_days", "Ważność w dniach", 3650),
                ("max_uses", "Limit użyć", 2**31 - 1),
            ]:
                spin = QSpinBox()
                spin.setRange(1, maximum)
                spin.setValue(offer["components"][0][field])
                form.addRow(title, spin)
                self.fields[field] = spin
            self.body.addLayout(form)
        else:
            self.table(
                ["Usługa", "Partner", "Cena", "Dni", "Limit użyć"],
                [
                    (
                        part["name"],
                        part["partner_name"],
                        money(part["price"]),
                        part["validity_days"],
                        part["max_uses"],
                    )
                    for part in offer["components"]
                ],
            )
        self.body.addWidget(
            label(
                "Zmiany nie wpływają na wydane kody. Sprzedaż wymaga dostępności wszystkich usług u partnerów.",
                "muted",
                True,
            )
        )
        self.add_buttons("Zapisz")
        self.initial = self.values()

    def values(self):
        return {
            "enabled": self.enabled.isChecked(),
            **{key: widget.value() for key, widget in self.fields.items()},
        }

    def changes(self):
        return {
            key: value
            for key, value in self.values().items()
            if value != self.initial[key]
        }


class ServiceDelegate(QStyledItemDelegate):
    def initStyleOption(self, option, index):  # noqa: N802 - Qt
        super().initStyleOption(option, index)
        if option.checkState == Qt.CheckState.Checked:
            option.state |= QStyle.StateFlag.State_Selected

    def editorEvent(self, event, model, option, index):  # noqa: N802 - Qt
        if (
            event.type() == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.MouseButton.LeftButton
            and option.rect.contains(event.position().toPoint())
        ):
            role = Qt.ItemDataRole.CheckStateRole
            checked = Qt.CheckState(index.data(role)) == Qt.CheckState.Checked
            state = Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked
            return model.setData(index, state.value, role)
        return super().editorEvent(event, model, option, index)


class PackageDialog(Dialog):
    def __init__(self, parent, offers):
        super().__init__(
            parent,
            "Nowy pakiet",
            "Wybierz co najmniej dwie usługi. Kliknięcie wiersza zmienia zaznaczenie.",
        )
        self.resize(650, 590)
        self.name = QLineEdit()
        self.name.setMaxLength(200)
        self.description = QPlainTextEdit()
        self.description.setFixedHeight(78)
        self.body.addWidget(label("Nazwa pakietu", "field"))
        self.body.addWidget(self.name)
        self.body.addWidget(label("Opis w sklepie", "field"))
        self.body.addWidget(self.description)
        self.listing = QListWidget()
        self.listing.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.listing.setItemDelegate(ServiceDelegate(self.listing))
        self.listing.setAccessibleName("Usługi w pakiecie")
        self.offers = offers
        for offer in offers:
            partner = offer["components"][0]["partner_name"]
            item = QListWidgetItem(
                f"{partner}  ·  {offer['name']}  ·  {money(offer['price'])}"
            )
            item.setToolTip(item.text())
            item.setCheckState(Qt.CheckState.Unchecked)
            self.listing.addItem(item)
        self.body.addWidget(self.listing)
        self.total = label("", "field")
        self.body.addWidget(self.total)
        self.add_buttons("Utwórz pakiet")
        self.listing.itemChanged.connect(self.validate)
        self.name.textChanged.connect(self.validate)
        self.description.textChanged.connect(self.validate)
        self.validate()

    def validate(self):
        selected = [
            offer
            for i, offer in enumerate(self.offers)
            if self.listing.item(i).checkState() == Qt.CheckState.Checked
        ]
        name = self.name.text().strip()
        description = self.description.toPlainText().strip()
        self.payload = {
            "name": name,
            "description": description,
            "offer_ids": [o["id"] for o in selected],
        }
        price = sum(Decimal(o["price"]) for o in selected)
        too_long = len(description) > 5000
        self.total.setText(
            "Skróć opis do 5000 znaków."
            if too_long
            else f"Wybrano {len(selected)} z {len(self.offers)}    ·    Cena pakietu    {money(price)}"
        )
        self.save.setEnabled(
            bool(name and description) and not too_long and len(selected) >= 2
        )


def show_history(parent, voucher, entries):
    dialog = Dialog(
        parent, "Historia użyć", voucher["name"] + "  ·  " + voucher["code"]
    )
    if entries:
        dialog.table(
            ["Numer użycia", "Data i godzina"],
            [(r["use_no"], moment(r["redeemed_at"])) for r in entries],
            1,
        )
        dialog.resize(510, 380)
    else:
        dialog.body.addWidget(label("Ten kod nie był jeszcze użyty."))
    dialog.add_buttons()
    dialog.exec()


def show_transaction(parent, data):
    info = f"{data['name']}  ·  {moment(data['purchased_at'])}  ·  {money(data['total_paid'])}"
    if data.get("refunded_at"):
        info += "\nZwrot całej kwoty  ·  " + moment(data["refunded_at"])
    dialog = Dialog(parent, f"Transakcja nr {data['transaction_id']}", info)
    amounts = {a["code"]: a for a in data["allocations"]}
    rows = []
    for voucher in data["vouchers"]:
        code = voucher["code"]
        part = amounts[code]
        rows.append(
            (
                code,
                voucher["name"],
                STATUSES[voucher["status"]],
                money(part["base_price"]),
                part["markup_percent"].replace(".", ",") + "%",
                money(part["markup_amount"]),
                money(part["price_paid"]),
            )
        )
    dialog.table(
        ["Kod", "Usługa", "Status", "Baza", "Stawka", "Marża", "Zapłacono"], rows, 1
    )
    dialog.resize(960, 410)
    dialog.add_buttons()
    dialog.exec()
