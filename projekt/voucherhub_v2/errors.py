MESSAGES = {
    "INVALID_CREDENTIALS": (401, "Nieprawidłowe dane logowania."),
    "NOT_AUTHENTICATED": (401, "Brak tokenu."),
    "INVALID_TOKEN": (401, "Token jest błędny lub wygasł."),
    "ACCOUNT_INACTIVE": (403, "Konto jest wyłączone."),
    "ROLE_FORBIDDEN": (403, "Rola nie uprawnia do tej operacji."),
    "PARTNER_NOT_FOUND": (404, "Nie znaleziono partnera."),
    "OFFER_NOT_AVAILABLE": (404, "Oferta nie jest dostępna w tym kanale."),
    "OFFER_NOT_FOUND": (404, "Nie znaleziono oferty."),
    "VOUCHER_NOT_FOUND": (404, "Nie znaleziono kodu w zakresie dostępu."),
    "TRANSACTION_NOT_FOUND": (404, "Nie znaleziono transakcji."),
    "OFFER_CHANGED": (409, "Warunki oferty uległy zmianie. Pobierz ją ponownie."),
    "PACKAGE_INVALID": (409, "Nie można utworzyć pakietu z tych ofert."),
    "PACKAGE_TERMS": (409, "Dla pakietu można zmienić tylko dostępność sprzedaży."),
    "SERVICE_MISMATCH": (409, "Kod dotyczy innej usługi."),
    "VOUCHER_ALREADY_USED": (409, "Wykorzystano limit kodu."),
    "VOUCHER_EXPIRED": (409, "Kod stracił ważność."),
    "VOUCHER_CANCELLED": (409, "Kod jest anulowany."),
    "TRANSACTION_USED": (
        409,
        "Wykorzystano co najmniej jedno wejście w tej transakcji.",
    ),
    "TRANSACTION_EXPIRED": (409, "Co najmniej jeden kod utracił ważność."),
    "ALREADY_REFUNDED": (409, "Transakcja została już zwrócona."),
    "IDEMPOTENCY_CONFLICT": (409, "Klucz przypisano do innego żądania."),
    "VALIDATION_ERROR": (422, "Dane żądania są nieprawidłowe."),
    "INTERNAL_ERROR": (500, "Wystąpił błąd serwera."),
    "PARTNER_RESPONSE_INVALID": (502, "Dane katalogu partnera są niespójne."),
    "PARTNER_UNAVAILABLE": (
        503,
        "Katalog partnera jest niedostępny. Sprawdź ustawienia źródła i połączenie.",
    ),
    "DATABASE_UNAVAILABLE": (503, "Brak połączenia z bazą."),
}


class ApplicationError(Exception):
    def __init__(
        self, code: str, field: str | None = None, *, detail: str | None = None
    ):
        self.code = code
        self.status, default_detail = MESSAGES[code]
        self.detail = detail or default_detail
        self.field = field
        super().__init__(code)
