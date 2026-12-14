import argparse
import sys
from decimal import Decimal
from getpass import getpass

from pwdlib import PasswordHash
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from voucherhub_v2.errors import ApplicationError
from voucherhub_v2.persistence import Offer, Operator, Partner, Service
from voucherhub_v2.persistence.database import Database
from voucherhub_v2.synchronization import CatalogSync

from .catalogs import LocalCatalogs


class AccountSetup:
    def __init__(self, session: Session):
        self.session = session
        self.passwords = PasswordHash.recommended()

    def create_operator(self, login: str) -> None:
        if not login or len(login) > 100:
            raise ValueError("Login musi zawierać od 1 do 100 znaków.")
        if self.session.scalar(select(Operator.id).limit(1)) is not None:
            raise ValueError("Operator już istnieje. Dane pozostają bez zmian.")
        self.session.add(
            Operator(login=login, password_hash=self._new_hash(login), active=True)
        )

    def create_demo(self) -> None:
        if self.session.scalar(select(Partner.id).limit(1)) is not None:
            raise ValueError("W bazie są już partnerzy. Nie zmieniono katalogów.")
        if self.session.scalar(select(Operator.id).limit(1)) is None:
            self.create_operator("demo_operator")
        catalogs = LocalCatalogs()
        sync = CatalogSync(self.session, catalogs.reader)
        for login, settings in catalogs.profiles.items():
            mode = settings.get("mode")
            if mode not in ("MOCK", "API"):
                raise ValueError(f"Niepoprawny tryb katalogu dla {login}.")
            partner = Partner(
                login=login,
                name=settings["name"],
                active=True,
                mode=mode,
                password_hash=self._new_hash(login),
                markup_percent=Decimal(settings["demo_markup_percent"]),
            )
            self.session.add(partner)
            self.session.flush()
            if mode == "API":
                continue
            sync.run(partner.id)
            for service_id, terms in settings["terms"].items():
                offer = self.session.scalars(
                    select(Offer)
                    .join(Offer.service)
                    .where(
                        Service.partner_id == partner.id,
                        Service.external_service_id == service_id,
                    )
                ).one()
                offer.max_uses = terms["max_uses"]
                offer.validity_days = terms["validity_days"]

    def _new_hash(self, login: str) -> str:
        value = getpass(f"Nowe hasło dla {login}: ")
        if not value.strip() or len(value) > 200 or value != getpass("Powtórz hasło: "):
            raise ValueError("Niepoprawne lub niezgodne hasła. Wycofano operację.")
        return self.passwords.hash(value)


def main() -> int:
    parser = argparse.ArgumentParser(description="Tworzenie lokalnych kont VoucherHub.")
    parser.add_argument("action", choices=("operator", "demo"))
    action = parser.parse_args().action
    if not sys.stdin.isatty():
        print("Wymagany jest terminal interaktywny.")
        return 1
    database = Database.from_environment()
    try:
        with database.transaction() as session:
            session.execute(
                text("LOCK TABLE v2.operators, v2.partners IN SHARE ROW EXCLUSIVE MODE")
            )
            setup = AccountSetup(session)
            if action == "operator":
                setup.create_operator(input("Login pierwszego operatora: ").strip())
            else:
                setup.create_demo()
    except ApplicationError as error:
        print(error.detail)
        return 1
    except (ValueError, EOFError, KeyboardInterrupt) as error:
        print(str(error) or "Przerwano. Nie zapisano zmian.")
        return 1
    except Exception:
        print(
            "Nie udało się utworzyć kont. Sprawdź stan bazy oraz konfigurację katalogów."
        )
        return 1
    finally:
        database.close()
    print("Zapisano dane kont.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
