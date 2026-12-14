from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from .catalog import CatalogError, Change, ServiceData
from .errors import ApplicationError
from .persistence import Partner, Service
from .persistence.offers import OfferCatalog
from .pricing import Price, PriceError
from .schemas import Sync
from .sources import CatalogReader, SourceUnavailableError

CatalogSource = Callable[[Partner], CatalogReader]


class CatalogSync:
    def __init__(self, session: Session, source: CatalogSource):
        self.session = session
        self.source = source
        self.catalog = OfferCatalog(session)

    def run(self, partner_id: int) -> Sync:
        partner = self.catalog.partner_for_edit(partner_id)
        try:
            return self._import(partner, self.source(partner))
        except SourceUnavailableError:
            raise ApplicationError("PARTNER_UNAVAILABLE") from None
        except (CatalogError, PriceError):
            raise ApplicationError("PARTNER_RESPONSE_INVALID") from None

    def _import(self, partner: Partner, reader: CatalogReader) -> Sync:
        incoming = reader.read()
        for item in incoming:
            Price(item.base_price, partner.markup_percent)
        self.catalog.lock_for_edit()
        services = self.catalog.services_for_partner(partner.id)
        stored = {service.external_service_id: service for service in services}
        changing_source = reader.mode != partner.mode
        if changing_source:
            incoming += self._withdraw_missing(stored, incoming)
            partner.mode = reader.mode

        counts = Counter()
        changed_ids = set()
        now = datetime.now(UTC)
        for item in incoming:
            service = stored.get(item.external_service_id)
            if service is None:
                service = Service(
                    partner=partner, external_service_id=item.external_service_id
                )
                self.session.add(service)
            elif changing_source or (service.offer and not service.active):
                self._check_identity(service, item)
            change = service.refresh(item, now)
            counts[change] += 1
            if change in (Change.UPDATED, Change.WITHDRAWN):
                changed_ids.add(service.offer.id)

        self.session.flush()
        self.catalog.update_packages(changed_ids)
        return Sync(
            partner_id=partner.id,
            mode=partner.mode,
            synced_at=now,
            created=counts[Change.CREATED],
            updated=counts[Change.UPDATED],
            withdrawn=counts[Change.WITHDRAWN],
        )

    @staticmethod
    def _withdraw_missing(
        stored: dict[str, Service], incoming: tuple[ServiceData, ...]
    ) -> tuple[ServiceData, ...]:
        missing = stored.keys() - {item.external_service_id for item in incoming}
        withdrawn = []
        for service_id in sorted(missing):
            service = stored[service_id]
            if service.offer and service.offer.available:
                raise ApplicationError(
                    "PARTNER_RESPONSE_INVALID",
                    detail=(
                        f"W nowym katalogu brakuje usługi o identyfikatorze {service_id}. "
                        "Sprawdź dane lub wyłącz poprzednią ofertę przed zmianą źródła."
                    ),
                )
            # Operator controls must not restore a service absent from the new source.
            withdrawn.append(
                replace(service.snapshot(), active=False, voucher_enabled=False)
            )
        return tuple(withdrawn)

    @staticmethod
    def _check_identity(service: Service, item: ServiceData) -> None:
        if service.name.strip().casefold() != item.name.strip().casefold():
            raise ApplicationError(
                "PARTNER_RESPONSE_INVALID",
                detail=(
                    f"Usługa {item.external_service_id} ma inną nazwę niż w poprzednim katalogu. "
                    "Sprawdź z partnerem, czy numer nadal oznacza tę samą usługę. "
                    "Dla innej usługi wymagany jest nowy identyfikator."
                ),
            )
