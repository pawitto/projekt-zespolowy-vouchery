import json
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from typing import Literal
from urllib.parse import urlsplit

from .catalog import CatalogError, ServiceData


class SourceUnavailableError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class HttpSource:
    url: str

    def fetch(self) -> bytes:
        try:
            address = urlsplit(self.url)
            host, port = address.hostname, address.port
        except ValueError as exc:
            raise SourceUnavailableError("Invalid catalog URL.") from exc

        if (
            not host
            or address.username is not None
            or address.query
            or address.fragment
            or port == 0
        ):
            raise SourceUnavailableError(
                "Expected a public catalog URL without filters."
            )
        if address.scheme == "https":
            client = HTTPSConnection
        elif address.scheme == "http" and host in {
            "localhost",
            "127.0.0.1",
            "::1",
            "host.docker.internal",
        }:
            client = HTTPConnection
        else:
            raise SourceUnavailableError("Use HTTPS or a local test server.")

        try:
            with closing(client(host, port, timeout=5)) as connection:
                connection.request(
                    "GET", address.path or "/", headers={"Accept": "application/json"}
                )
                with connection.getresponse() as response:
                    if response.status != 200:
                        raise SourceUnavailableError("Catalog request failed.")
                    if response.headers.get_content_type() != "application/json":
                        raise CatalogError("Expected application/json.")
                    limit = 2 * 1024 * 1024
                    body = response.read(limit + 1)
                    if len(body) > limit or response.length:
                        raise CatalogError("Oversized or incomplete catalog.")
                    return body
        except (OSError, HTTPException, UnicodeError) as exc:
            raise SourceUnavailableError("Could not read the catalog.") from exc


class PartnerAMapper:
    @staticmethod
    def map_service(row: dict) -> ServiceData:
        identifier = row["id"]
        if type(identifier) is not int or identifier <= 0:
            raise CatalogError("Expected a positive service identifier.")
        price = row["cena"]
        if type(price) not in (int, Decimal):
            raise CatalogError("Expected a numeric price.")
        return ServiceData(
            str(identifier),
            row["nazwa"],
            row["opis"],
            Decimal(price),
            row["aktywna"],
            row["dostepnaJakoVoucher"],
        )


@dataclass(frozen=True, slots=True)
class CatalogReader:
    fetch: Callable[[], bytes]
    map_service: Callable[[dict], ServiceData]
    mode: Literal["MOCK", "API"]

    def read(self) -> tuple[ServiceData, ...]:
        raw = self.fetch()
        try:
            rows = json.loads(raw, parse_float=Decimal)
            if not isinstance(rows, list) or not rows:
                raise CatalogError("Missing or empty catalog.")
            services = tuple(self.map_service(row) for row in rows)
            if len({item.external_service_id for item in services}) != len(services):
                raise CatalogError("Duplicate service identifier.")
            return services
        except (
            KeyError,
            TypeError,
            ValueError,
            ArithmeticError,
            RecursionError,
        ) as exc:
            raise CatalogError("Invalid catalog response.") from exc
