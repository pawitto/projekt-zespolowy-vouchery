from functools import partial
from pathlib import Path

from api_client import ApiClient, ApiError, ConnectionLostError, SessionExpiredError
from PySide6.QtCore import QLibraryInfo, QLocale, Qt, QThread, QTranslator
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)
from widoki.elementy import button, icon, label
from widoki.strony import (
    OffersPage,
    PartnersPage,
    SettlementsPage,
    TransactionsPage,
    VouchersPage,
)

BASE = Path(__file__).resolve().parent


class Request(QThread):
    def __init__(self, work, done):
        super().__init__()
        self.work = work
        self.done = done
        self.error = None

    def run(self):
        try:
            self.result = self.work()
        except ApiError as error:
            self.error = error
        except Exception:
            self.error = ApiError("Nie udało się odczytać danych z API.")


class LoginPage(QWidget):
    def __init__(self, submit, message):
        super().__init__()
        page = QVBoxLayout(self)
        page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card = QFrame()
        card.setFixedWidth(448)
        card.setObjectName("box")
        page.addWidget(card)
        form = QVBoxLayout(card)
        form.setContentsMargins(32, 26, 32, 28)
        form.setSpacing(10)
        brand = QHBoxLayout()
        logo = label()
        logo.setPixmap(icon("brand", size=32).pixmap(32, 32))
        brand.addWidget(logo)
        brand.addWidget(label("VoucherHub", "heading"))
        brand.addStretch()
        form.addLayout(brand)
        art = label()
        image = QPixmap(str(BASE.parent / "strona_www" / "art" / "lake.svg"))
        art.setPixmap(
            image.scaledToWidth(382, Qt.TransformationMode.SmoothTransformation)
        )
        form.addWidget(art)
        form.addWidget(label("Panel operatora", "heading"))
        self.login = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        for text, field, limit in [
            ("Login", self.login, 100),
            ("Hasło", self.password, 200),
        ]:
            field.setAccessibleName(text)
            field.setMaxLength(limit)
            form.addWidget(label(text, "field"))
            form.addWidget(field)
        self.message = label(message, "warning", True)
        form.addWidget(self.message)
        form.addWidget(button("Zaloguj się", submit, "primary"))
        self.login.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(submit)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        polish = QLocale("pl_PL")
        QLocale.setDefault(polish)
        self.setLocale(polish)
        app = QApplication.instance()
        self.translation = QTranslator(self)
        self.translation.load(
            "qtbase_pl", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        )
        app.installTranslator(self.translation)
        app.setStyle("Fusion")
        app.setStyleSheet(
            (BASE / "styl.qss")
            .read_text(encoding="utf-8")
            .replace("@DIR@", BASE.as_posix())
        )
        self.setWindowIcon(icon("brand", size=32))
        self.setWindowTitle("VoucherHub  ·  Panel operatora")
        self.setMinimumSize(980, 620)
        area = self.screen().availableGeometry()
        self.resize(min(1200, area.width() - 32), min(720, area.height() - 48))
        self.task = None
        self.show_login()

    def show_login(self, message=""):
        self.api = ApiClient()
        self.sign_in = LoginPage(self.login, message)
        self.setCentralWidget(self.sign_in)
        self.sign_in.login.setFocus()
        self.page = None
        self.workspace = None

    def login(self):
        login = self.sign_in.login.text().strip()
        password = self.sign_in.password.text()
        if not login or not password:
            self.sign_in.message.setText("Wpisz login i hasło.")
            return
        self.sign_in.password.clear()
        self.sign_in.message.setText("Logowanie…")
        self.run(
            partial(self.api.login, login, password), lambda _: self.open_panel(login)
        )

    def logout(self):
        self.api.logout()
        self.show_login()

    def open_panel(self, login):
        content = QWidget()
        self.workspace = QHBoxLayout(content)
        self.workspace.setContentsMargins(0, 0, 0, 0)
        self.workspace.setSpacing(0)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(225)
        self.workspace.addWidget(side)
        nav = QVBoxLayout(side)
        nav.setContentsMargins(16, 30, 16, 20)
        nav.setSpacing(6)
        logo = label()
        logo.setPixmap(icon("brand", "#ffd59c", 31).pixmap(31, 31))
        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 0)
        brand.addWidget(logo)
        brand.addWidget(label("VoucherHub", "brand"), 1)
        nav.addLayout(brand)
        nav.addWidget(label("Panel operatora", "caption"))
        group = QButtonGroup(side)
        for page in [
            OffersPage,
            PartnersPage,
            VouchersPage,
            TransactionsPage,
            SettlementsPage,
        ]:
            if page in (OffersPage, VouchersPage):
                nav.addSpacing(20)
                nav.addWidget(
                    label("KATALOG" if page == OffersPage else "SPRZEDAŻ", "section")
                )
            item = button(
                page.title,
                lambda _checked, target=page: self.navigate(target),
                "nav",
                page.resource,
            )
            item.setCheckable(True)
            item.setChecked(page == OffersPage)
            group.addButton(item)
            nav.addWidget(item)
        nav.addStretch()
        nav.addWidget(label("OPERATOR", "section"))
        account = label(login, "account")
        account.setToolTip(login)
        nav.addWidget(account)
        nav.addWidget(button("Wyloguj się", self.logout, "logout", "logout"))
        self.setCentralWidget(content)
        self.sign_in = None
        self.navigate(OffersPage)

    def navigate(self, page_type):
        if self.page:
            self.workspace.removeWidget(self.page)
            self.page.hide()
            self.page.deleteLater()
        self.page = page_type(self)
        self.workspace.addWidget(self.page, 1)
        self.page.refresh()

    def run(self, work, done):
        if self.task:
            return
        self.centralWidget().setEnabled(False)
        self.setCursor(Qt.CursorShape.BusyCursor)
        if self.page:
            self.page.show_loading()
        self.task = Request(work, done)
        self.task.finished.connect(self.finished_request)
        self.task.start()

    def finished_request(self):
        task = self.task
        self.task = None
        task.deleteLater()
        self.centralWidget().setEnabled(True)
        self.unsetCursor()
        if self.page:
            self.page.show_count()
        error = task.error
        if error and self.page and not self.page.rows:
            self.page.clear()
        if not error:
            task.done(task.result)
        elif self.sign_in:
            self.sign_in.message.setText(str(error))
            self.sign_in.password.setFocus()
        elif isinstance(error, SessionExpiredError):
            self.api.logout()
            self.show_login(str(error))
        elif isinstance(error, ConnectionLostError):
            options = QMessageBox.StandardButton
            reply = QMessageBox.warning(
                self,
                "Połączenie z API",
                str(error)
                + "\nPonów tę samą operację albo anuluj i sprawdź stan danych.",
                options.Retry | options.Cancel,
            )
            if reply == options.Retry:
                self.run(task.work, task.done)
        else:
            QMessageBox.warning(self, "VoucherHub", str(error))

    def closeEvent(self, event):  # noqa: N802 - Qt
        if self.task:
            event.ignore()
        else:
            self.api.logout()
            event.accept()
