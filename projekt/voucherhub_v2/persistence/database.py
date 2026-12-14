import os
from contextlib import AbstractContextManager
from typing import Self

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema

from . import SCHEMA, Base


class Database:
    def __init__(self, address: str):
        self.engine = create_engine(
            address,
            pool_pre_ping=True,
            hide_parameters=True,
            connect_args={"options": "-c timezone=UTC", "connect_timeout": 5},
        )
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    @classmethod
    def from_environment(cls) -> Self:
        return cls(os.environ["DATABASE_URL"])

    def initialize(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(CreateSchema(SCHEMA, if_not_exists=True))
            Base.metadata.create_all(connection)

    def transaction(self) -> AbstractContextManager[Session]:
        return self.sessions.begin()

    def close(self) -> None:
        self.engine.dispose()
