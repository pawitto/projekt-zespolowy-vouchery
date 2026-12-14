import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from voucherhub_v2.catalog import CatalogError, ServiceData
from voucherhub_v2.persistence import Partner
from voucherhub_v2.sources import (
    CatalogReader,
    HttpSource,
    PartnerAMapper,
    SourceUnavailableError,
)

SOURCES = Path(__file__).resolve().parents[1] / "partnerzy"


@dataclass(frozen=True, slots=True)
class FileSource:
    path: Path

    def fetch(self) -> bytes:
        try:
            return self.path.read_bytes()
        except (OSError, ValueError) as exc:
            raise SourceUnavailableError("Catalog file unavailable.") from exc


class LocalMapper:
    @staticmethod
    def map_service(row: dict) -> ServiceData:
        price = row["base_price"]
        if not isinstance(price, str) or not re.fullmatch(
            r"(0|[1-9][0-9]{0,11})\.[0-9]{2}", price
        ):
            raise CatalogError("Invalid local price.")
        return ServiceData(
            row["external_service_id"],
            row["name"],
            row["description"],
            Decimal(price),
            row["active"],
            row["voucher_enabled"],
        )


class LocalCatalogs:
    def __init__(self):
        settings = json.loads(
            (SOURCES / "zrodla_lokalne.json").read_text(encoding="utf-8")
        )
        self.profiles = {item["login"]: item for item in settings.values()}

    def reader(self, partner: Partner) -> CatalogReader:
        settings = self.profiles.get(partner.login)
        if not settings:
            raise SourceUnavailableError("Partner configuration not found.")
        mapper = {"partner_a": PartnerAMapper, "local": LocalMapper}.get(
            settings.get("format")
        )
        if mapper is None:
            raise SourceUnavailableError("Unknown catalog format.")

        mode = settings.get("mode")
        if mode == "MOCK":
            filename = settings.get("file")
            if not isinstance(filename, str) or not filename.strip():
                raise SourceUnavailableError("Missing partner catalog file.")
            source = FileSource(SOURCES / filename.strip())
        elif mode == "API":
            url = settings.get("catalog_url")
            if not isinstance(url, str) or not url.strip():
                raise SourceUnavailableError("Missing partner catalog URL.")
            source = HttpSource(url.strip())
        else:
            raise SourceUnavailableError("Unknown catalog mode.")
        return CatalogReader(source.fetch, mapper.map_service, mode)
