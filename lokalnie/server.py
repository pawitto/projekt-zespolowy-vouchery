import os
from secrets import token_urlsafe

from fastapi import FastAPI
from sqlalchemy import select
from voucherhub_v2.api import create_app
from voucherhub_v2.persistence import Partner
from voucherhub_v2.persistence.database import Database

from .catalogs import LocalCatalogs


class LocalDatabase(Database):
    def __init__(self, address: str):
        super().__init__(address)
        self.catalogs = LocalCatalogs()

    def initialize(self) -> None:
        super().initialize()
        with self.transaction() as session:
            for partner in session.scalars(select(Partner)):
                profile = self.catalogs.profiles.get(partner.login)
                if profile:
                    partner.name = profile["name"]


def build_app() -> FastAPI:
    secret = os.environ.get("JWT_SECRET") or token_urlsafe(48)
    database = LocalDatabase.from_environment()
    return create_app(database, secret, database.catalogs.reader)
