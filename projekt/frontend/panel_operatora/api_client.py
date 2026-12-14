import os

import requests


class ApiError(Exception):
    pass


class SessionExpiredError(ApiError):
    pass


class ConnectionLostError(ApiError):
    pass


class ApiClient:
    def __init__(self):
        address = os.getenv("VOUCHERHUB_API_URL", "http://127.0.0.1:8000")
        self.base_url = address.rstrip("/") + "/api/v2/operator/"
        self.session = requests.Session()

    def login(self, login, password):
        data = self._request(
            "POST", "login", json={"login": login, "password": password}
        )
        self.session.headers["Authorization"] = "Bearer " + data["access_token"]

    def logout(self):
        self.session.headers.pop("Authorization", None)
        self.session.close()

    def _request(self, method, path, *, csv=False, key=None, **options):
        headers = {"Accept": "text/csv" if csv else "application/json"}
        if key:
            headers["Idempotency-Key"] = key
        try:
            response = self.session.request(
                method,
                self.base_url + path,
                headers=headers,
                timeout=(4, 15),
                allow_redirects=False,
                **options,
            )
            if response.status_code in (401, 403) and path != "login":
                raise SessionExpiredError("Sesja zakończona. Zaloguj się ponownie.")
            if response.status_code in (200, 201):
                if csv:
                    if not response.headers.get("Content-Type", "").startswith(
                        "text/csv"
                    ):
                        raise ApiError("Serwer nie zwrócił pliku CSV.")
                    return response.content
                return response.json()
            error = response.json()
            if (
                response.status_code >= 500
                and error.get("code") != "PARTNER_RESPONSE_INVALID"
            ):
                raise ConnectionLostError(error["detail"])
            raise ApiError(error["detail"])
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            raise ConnectionLostError(
                "Brak prawidłowej odpowiedzi API. Sprawdź połączenie."
            ) from error

    def _items(self, path, **params):
        rows = []
        while True:
            page = self._request(
                "GET", path, params={**params, "limit": 100, "offset": len(rows)}
            )
            rows.extend(page["items"])
            if not page["items"] or len(rows) >= page["total"]:
                return rows

    def overview(self, resource, month):
        if resource == "transactions":
            return [], self._items(resource, month=month)
        partners = self._items("partners")
        if resource == "partners":
            rows = partners
        elif resource == "settlements":
            rows = self._request("GET", resource, params={"month": month})["items"]
        else:
            rows = self._items(resource)
        return partners, rows

    def change_markup(self, partner_id, percent):
        return self._request(
            "PATCH", f"partners/{partner_id}", json={"markup_percent": percent}
        )

    def change_offer(self, offer_id, changes):
        return self._request("PATCH", f"offers/{offer_id}", json=changes)

    def sync(self, partner_id, key):
        return self._request("POST", f"partners/{partner_id}/sync", key=key)

    def create_package(self, package, key):
        return self._request("POST", "packages", key=key, json=package)

    def redemptions(self, code):
        return self._items(f"vouchers/{code}/redemptions")

    def transaction(self, number):
        return self._request("GET", f"transactions/{number}")

    def export(self, month, partner_id):
        return self._request(
            "GET",
            "settlements",
            csv=True,
            params={"month": month, "partner_id": partner_id},
        )
