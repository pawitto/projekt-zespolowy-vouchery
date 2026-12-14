# VoucherHub v2

Centralny system sprzedaży, realizacji i rozliczania voucherów opracowany przez grupę D. Wspólny katalog obejmuje usługi salonu masażu, studia fitness i hotelu. Sprzedaż prowadzona jest przez sklep internetowy oraz stacjonarnie u partnerów.

[Uruchomienie](#uruchomienie) · [Panel operatora](#panel-operatora) · [Zasady sprzedaży](#zasady-sprzedaży) · [Architektura](#architektura) · [Integracja partnerów](#integracja-partnerów) · [API](#api) · [Diagnostyka](#diagnostyka)

> **Wersja demonstracyjna**
>
> Płatności, zwroty środków i wysyłka wiadomości e-mail są symulowane. Transakcje, kody i historia użyć są zapisywane w bazie danych.

## Uruchomienie

Polecenia przygotowano dla powłoki *PowerShell*. Wykonuje się je w katalogu głównym repozytorium, w którym znajduje się plik [compose.yaml](compose.yaml).

### Docker Compose

W systemie Windows wymagany jest *Docker Desktop* w trybie kontenerów Linux. W kontenerach uruchamiane są PostgreSQL 18, API oraz sklep WWW. [Panel operatora](#panel-operatora) działa bezpośrednio na komputerze.

```powershell
docker compose up -d --build --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health
```

Oczekiwany stan kontenerów to `healthy` dla `pg-v2` i `api` oraz `Up` dla `www`. W odpowiedzi z `/health` pola `status` i `database` powinny mieć wartość `ok`.

### Dane demonstracyjne

**Tylko przy pustej bazie** należy utworzyć konta i załadować przykładowy katalog. Hasło każdego konta wprowadza się dwukrotnie w terminalu.

```powershell
docker compose exec api python -m lokalnie.accounts demo
```

| Konto | Zakres dostępu |
| --- | --- |
| `demo_operator` | Panel operatora i API grupy D |
| `demo_a` | API partnera — salon masażu |
| `demo_b` | API partnera — studio fitness |
| `demo_c` | API partnera — hotel |

Po zakończeniu konfiguracji w [sklepie WWW](http://127.0.0.1:8080/) dostępne są trzy przykładowe oferty. Zakup nie wymaga logowania.

### Adresy lokalne

| Usługa | Adres |
| --- | --- |
| Sklep WWW | <http://127.0.0.1:8080/> |
| Swagger UI | <http://127.0.0.1:8000/docs> |
| Schemat OpenAPI | <http://127.0.0.1:8000/openapi.json> |
| Stan API i bazy | <http://127.0.0.1:8000/health> |
| PostgreSQL | `127.0.0.1:5432` na komputerze, `pg-v2:5432` w sieci Compose |

<details>
<summary><strong>Zatrzymanie i ponowne uruchomienie usług</strong></summary>

| Cel | Polecenie |
| --- | --- |
| Zatrzymanie z zachowaniem danych | `docker compose stop` |
| Ponowne uruchomienie | `docker compose up -d --wait` |
| Przebudowanie obrazu po zmianie kodu API | `docker compose up -d --build --wait` |

Domyślną nazwą projektu Compose jest `voucherhub-lokalnie-v2`. Jeżeli przy pierwszym uruchomieniu użyto opcji `-p`, tę samą nazwę należy stosować we wszystkich poleceniach Compose. Każdy projekt korzysta z osobnego woluminu bazy danych.

</details>

<details>
<summary><strong>Uruchomienie bez Dockera w systemie Windows</strong></summary>

Wymagane są Python 3.14 oraz PostgreSQL 18 na porcie `5432`. Zakłada się istnienie bazy `voucherhub` i użytkownika `voucherhub` z prawem do tworzenia w niej schematów.

Przed pierwszym uruchomieniem należy zainstalować zależności API.

```powershell
py -3.14 -m pip install --user uv==0.13.13
py -3.14 -m uv sync --project .\projekt --locked --no-dev --no-install-project
```

Połączenie z bazą konfiguruje się w dwóch terminalach PowerShell. Poniższy blok należy wykonać w obu.

```powershell
$api = '.\projekt\.venv\Scripts\python.exe'
$env:PYTHONPATH = (Resolve-Path .\projekt).Path
$env:DATABASE_URL = 'postgresql+psycopg://voucherhub@127.0.0.1:5432/voucherhub'
$login = Get-Credential -UserName voucherhub -Message 'PostgreSQL'
$env:PGPASSWORD = $login.GetNetworkCredential().Password
```

**Terminal 1 — serwer API**

```powershell
& $api -m uvicorn lokalnie.server:build_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

**Terminal 2 — kontrola połączenia i sklep WWW**

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Po potwierdzeniu połączenia z bazą konta demonstracyjne tworzy się tylko wtedy, gdy baza jest pusta.

```powershell
& $api -m lokalnie.accounts demo
```

W tym samym terminalu uruchamia się serwer sklepu.

```powershell
py -3.14 -m http.server 8080 --bind 127.0.0.1 --directory .\projekt\frontend\strona_www
```

Oba terminale pozostają otwarte podczas pracy systemu.

</details>

## Panel operatora

Panel *PySide6* wymaga działającego API i lokalnej instalacji Pythona z poleceniem `py`. Do testów wykorzystano Python 3.12.

### Instalacja zależności

Środowisko tworzy się jednorazowo, przed pierwszym uruchomieniem panelu.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\projekt\frontend\panel_operatora\requirements.txt
```

### Uruchomienie aplikacji

```powershell
.\.venv\Scripts\python.exe .\projekt\frontend\panel_operatora\main.py
```

Do logowania służy konto `demo_operator` z hasłem ustalonym podczas tworzenia kont.

<details>
<summary><strong>Funkcje panelu operatora</strong></summary>

| Widok | Zakres funkcji |
| --- | --- |
| Oferty | Ustalanie okresu ważności i limitu użyć, tworzenie pakietów, włączanie i wyłączanie sprzedaży |
| Partnerzy | Synchronizacja katalogów i ustalanie stawki marży od ceny bazowej |
| Vouchery | Kontrola statusu kodu, liczby wykorzystanych wejść i historii użyć |
| Transakcje | Podgląd zakupów, wydanych kodów i kwot z chwili sprzedaży |
| Rozliczenia | Zestawienie sprzedaży, zwrotów, salda partnera i marży oraz eksport do CSV |

Wycofanie pakietu ze sprzedaży wymaga odznaczenia pola **Włącz sprzedaż** w widoku **Oferty → Edytuj ofertę** i zapisania zmian.

</details>

## Zasady sprzedaży

- **Oferta pojedyncza** odpowiada jednej usłudze partnera. Przy zakupie karnetu wydawany jest jeden kod z określonym limitem użyć.
- **Pakiet** łączy co najmniej dwie różne oferty pojedyncze. Zakup pakietu stanowi jedną transakcję. Dla każdej usługi wydawany jest osobny kod z własnym limitem użyć i terminem ważności.
- **Zmiana warunków sprzedaży** dotyczy przyszłych zakupów. Wydane vouchery zachowują warunki z chwili sprzedaży. Wyłączenie oferty wstrzymuje także sprzedaż zawierających ją pakietów.
- **Zwrot** obejmuje całą transakcję. Wszystkie wydane w niej kody muszą być ważne i niewykorzystane.

<details>
<summary><strong>Przykład zakupu pakietu</strong></summary>

1. W widoku **Oferty → Nowy pakiet** należy podać nazwę i opis pakietu oraz zaznaczyć masaż klasyczny i karnet fitness. Po utworzeniu pakietu i odświeżeniu sklepu oferta jest dostępna w zakładce **Pakiety**.
2. Przy zakupie w sklepie wymagany jest adres e-mail, np. `klient@example.com`. Oba kody należy zachować przed zamknięciem potwierdzenia. Służy do tego opcja **Drukuj lub zapisz jako PDF**.
3. Po odświeżeniu widoków **Transakcje** i **Vouchery** w panelu operatora widoczna jest jedna transakcja oraz dwa vouchery.

| Składnik pakietu | Limit użyć | Cena początkowa |
| --- | ---: | ---: |
| Masaż klasyczny całego ciała | 1 | 201,60 zł |
| Karnet 10 wejść | 10 | 220,00 zł |
| **Łącznie** | | **421,60 zł** |

Potwierdzenie przedstawia stan z chwili zakupu. Funkcja **Sprawdź kod** wyświetla bieżący stan bez rejestrowania użycia.

</details>

## Architektura

[Sklep WWW](projekt/frontend/strona_www/), [panel operatora](projekt/frontend/panel_operatora/) oraz systemy partnerów korzystają ze wspólnego [API](projekt/voucherhub_v2/api.py) opartego na *FastAPI*. Po stronie serwera wydzielono logikę biznesową oraz [warstwę dostępu do danych](projekt/voucherhub_v2/persistence/) opartą na *SQLAlchemy*.

| Klasa | Odpowiedzialność |
| --- | --- |
| [`CatalogSync`](projekt/voucherhub_v2/synchronization.py) | Import usług i aktualizacja dostępności ofert |
| [`OfferManager`](projekt/voucherhub_v2/offers.py) | Ustalanie warunków sprzedaży, zmiana marży i tworzenie pakietów |
| [`SaleService`](projekt/voucherhub_v2/sales.py) | Rejestracja zakupu i wydawanie voucherów |
| [`VoucherService`](projekt/voucherhub_v2/vouchers.py) | Rejestracja użycia kodu i anulowanie zakupu |
| [`SalesRegister`](projekt/voucherhub_v2/persistence/reports.py) | Odczyt transakcji i obliczanie miesięcznych rozliczeń |

## Integracja partnerów

Usługi, ceny bazowe i dostępność pochodzą z katalogów partnerów. W pliku [partnerzy/zrodla_lokalne.json](partnerzy/zrodla_lokalne.json) dla każdego partnera określa się tryb pobierania danych.

- `MOCK` — domyślny odczyt z [lokalnych plików JSON](partnerzy/mock/).
- `API` — pobieranie katalogu z adresu `catalog_url` po wybraniu opcji **Partnerzy → Synchronizuj**.

W sklepie wyświetla się ostatni poprawnie zapisany katalog. Zakup nie powoduje ponownego importu usług ani rezerwacji terminu u partnera.

<details>
<summary><strong>Konfiguracja połączenia z salonem masażu</strong></summary>

Pełny katalog salonu pobiera się przez `GET /api/services`. Przed zmianą źródła należy potwierdzić zgodność identyfikatorów i nazw usług. Oferty bez odpowiednika w nowym katalogu wymagają wcześniejszego wyłączenia sprzedaży.

1. W sekcji `A` należy ustawić `mode` na `API`, podać pełny adres w `catalog_url` i pozostawić `format` równy `partner_a`.
2. Po zapisaniu konfiguracji wymagane jest ponowne uruchomienie API. W środowisku Docker służy do tego polecenie `docker compose restart api`.
3. Po ponownym zalogowaniu do panelu operatora należy zaznaczyć salon w widoku **Partnerzy** i wybrać **Synchronizuj**.

Jeżeli serwer salonu działa na komputerze z Docker Desktop, w adresie katalogu stosuje się `host.docker.internal` z portem serwera salonu. Adres `127.0.0.1` wewnątrz kontenera wskazuje sam kontener.

</details>

Import usług salonu masażu sprawdzono z serwerem testowym. Połączenie z rzeczywistym systemem partnera wymaga wspólnej weryfikacji. Dla studia fitness i hotelu przygotowano przykładowe formaty danych.

## API

[Swagger UI](http://127.0.0.1:8000/docs) umożliwia wykonanie 25 operacji. Definicje pól i odpowiedzi opisano w [schemacie OpenAPI](http://127.0.0.1:8000/openapi.json) dla wersji API `2.0.1`.

### Uwierzytelnianie

W żądaniu logowania przekazuje się `login` i `password`. W oknie **Authorize** w Swagger UI należy podać samą wartość `access_token` w polu `partnerToken` lub `operatorToken`. Poza Swagger UI stosuje się nagłówek `Authorization: Bearer <access_token>`.

Token jest ważny przez 8 godzin. Przy domyślnej konfiguracji po restarcie API wymagane jest ponowne logowanie.

### Parametry i ponawianie żądań

- `{offer_id}` oznacza identyfikator `id` z katalogu. Przy sprzedaży wymagana jest aktualna wartość `version` oferty.
- `{code}` oznacza kod z tablicy `vouchers` w odpowiedzi na zakup.
- Każde żądanie `POST` poza logowaniem wymaga nagłówka `Idempotency-Key` z UUID. Ponowienie tego samego żądania z tym samym kluczem pozwala odzyskać wynik. Każda nowa operacja, w tym kolejne użycie karnetu, wymaga nowego klucza. Do wygenerowania UUID w powłoce PowerShell służy polecenie `New-Guid`.

### Wykaz operacji

<details>
<summary><strong>Dostęp publiczny</strong> (7 operacji)</summary>

| Metoda | Ścieżka | Zastosowanie |
| --- | --- | --- |
| `GET` | `/health` | Stan serwera i bazy |
| `GET` | `/api/v2/offers` | Katalog dostępnych ofert i pakietów |
| `GET` | `/api/v2/offers/{offer_id}` | Szczegóły oferty i jej aktualna wersja |
| `POST` | `/api/v2/offers/{offer_id}/purchase` | Zakup przez WWW z polami `email` i `version` |
| `GET` | `/api/v2/vouchers/{code}` | Bieżący stan vouchera |
| `POST` | `/api/v2/partner/login` | Logowanie partnera |
| `POST` | `/api/v2/operator/login` | Logowanie operatora |

</details>

<details>
<summary><strong>Partner</strong> (7 operacji)</summary>

Dostęp partnera ograniczono do własnych ofert i kodów. Sprzedaż stacjonarna obejmuje wyłącznie oferty pojedyncze i nie wymaga adresu e-mail.

| Metoda | Ścieżka | Zastosowanie |
| --- | --- | --- |
| `GET` | `/api/v2/partner/me` | Profil partnera |
| `GET` | `/api/v2/partner/offers` | Własne oferty i karnety |
| `POST` | `/api/v2/partner/sales` | Sprzedaż stacjonarna z polami `offer_id` i `version` |
| `GET` | `/api/v2/partner/vouchers` | Kody partnera z obu kanałów sprzedaży |
| `GET` | `/api/v2/partner/vouchers/{code}` | Weryfikacja kodu i identyfikatora usługi |
| `POST` | `/api/v2/partner/vouchers/{code}/redeem` | Rejestracja jednego użycia |
| `POST` | `/api/v2/partner/vouchers/{code}/cancel` | Zwrot całej transakcji na podstawie kodu partnera |

Przed realizacją należy sprawdzić status `ACTIVE`, liczbę pozostałych użyć (`remaining_uses`) i zgodność identyfikatora usługi. Po wykonaniu usługi w żądaniu `redeem` przekazuje się `external_service_id` z odpowiedzi na weryfikację kodu. Żądanie `cancel` wysyła się bez treści.

</details>

<details>
<summary><strong>Operator</strong> (11 operacji)</summary>

| Metoda | Ścieżka | Zastosowanie |
| --- | --- | --- |
| `GET` | `/api/v2/operator/partners` | Lista partnerów i źródeł katalogów |
| `PATCH` | `/api/v2/operator/partners/{partner_id}` | Zmiana stawki marży (`markup_percent`) |
| `POST` | `/api/v2/operator/partners/{partner_id}/sync` | Synchronizacja katalogu partnera |
| `GET` | `/api/v2/operator/offers` | Wszystkie oferty, również wyłączone ze sprzedaży |
| `PATCH` | `/api/v2/operator/offers/{offer_id}` | Zmiana warunków sprzedaży |
| `POST` | `/api/v2/operator/packages` | Utworzenie pakietu z ofert pojedynczych |
| `GET` | `/api/v2/operator/vouchers` | Lista voucherów |
| `GET` | `/api/v2/operator/vouchers/{code}/redemptions` | Historia użyć vouchera |
| `GET` | `/api/v2/operator/transactions` | Lista transakcji z miesiąca sprzedaży |
| `GET` | `/api/v2/operator/transactions/{transaction_id}` | Kody, kwoty i zwrot dla wybranej transakcji |
| `GET` | `/api/v2/operator/settlements` | Rozliczenia miesięczne w JSON lub CSV |

Lista transakcji i rozliczenia wymagają parametru `month` w formacie `RRRR-MM`. Miesiąc wyznacza się według strefy `Europe/Warsaw`. Sprzedaż i zwrot rozlicza się w miesiącach, w których zostały zarejestrowane. Parametr `partner_id` ogranicza raport do jednego partnera. Nagłówek `Accept: text/csv` umożliwia eksport CSV.

</details>

### Statusy voucherów

| Status | Znaczenie |
| --- | --- |
| `ACTIVE` | Kod jest ważny i można go użyć. |
| `USED` | Wyczerpano limit użyć. |
| `EXPIRED` | Upłynął termin ważności określony w polu `expires_at`. |
| `CANCELLED` | Anulowano zakup i zarejestrowano zwrot. |

## Diagnostyka

| Objaw | Zalecane postępowanie |
| --- | --- |
| Zajęty port `5432`, `8000` lub `8080` | Polecenie `docker ps` wskazuje kontenery zajmujące porty. Przed uruchomieniem kolejnej instancji należy zatrzymać poprzednią. |
| Brak danych po ponownym uruchomieniu | Nazwę projektu i powiązany wolumin można sprawdzić poleceniami `docker compose ls -a` oraz `docker volume ls`. |
| Brak potwierdzenia po zakupie | W sklepie dostępna jest opcja **Ponów to samo żądanie**. Po odświeżeniu karty można użyć opcji **Wróć do zakupu**, jeżeli zachowano dane sesji. |

<details>
<summary><strong>Polskie znaki w Windows PowerShell 5.1</strong></summary>

Jeśli w wyniku `Invoke-RestMethod` nazwy usług zawierają błędne znaki, należy jawnie zdekodować odpowiedź jako UTF-8.

```powershell
$web = New-Object System.Net.WebClient
$bytes = $web.DownloadData('http://127.0.0.1:8000/api/v2/offers')
$web.Dispose()
$offers = [Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json
$offers.items | Format-Table name, price
```

</details>

<details>
<summary><strong>Kody błędów API</strong></summary>

W odpowiedzi z błędem pole `code` identyfikuje przyczynę, `detail` zawiera opis, a opcjonalne `field` wskazuje pole wymagające poprawy.

| HTTP | Kod lub przyczyna | Znaczenie |
| --- | --- | --- |
| `401` | Brak ważnego uwierzytelnienia | Wymagane jest poprawne logowanie lub odnowienie sesji. |
| `403` | Brak uprawnień | Konto jest wyłączone lub rola nie pozwala na wykonanie operacji. |
| `404` | `VOUCHER_NOT_FOUND` | Kod nie istnieje lub należy do innego partnera. |
| `409` | `OFFER_CHANGED` | Przed zakupem należy ponownie pobrać i potwierdzić warunki oferty. |
| `409` | `VOUCHER_ALREADY_USED` | Wyczerpano limit użyć kodu. |
| `409` | `IDEMPOTENCY_CONFLICT` | Użyto klucza przypisanego do innego żądania. |
| `422` | `VALIDATION_ERROR` | Wymagana jest weryfikacja danych i nagłówków żądania. |
| `500` | `INTERNAL_ERROR` | Wystąpił nieoczekiwany błąd serwera. |
| `502` | `PARTNER_RESPONSE_INVALID` | Otrzymano nieprawidłowy lub niespójny katalog. |
| `503` | `PARTNER_UNAVAILABLE` | Nie udało się pobrać katalogu partnera. |
| `503` | `DATABASE_UNAVAILABLE` | Brak połączenia z bazą danych. |

</details>
