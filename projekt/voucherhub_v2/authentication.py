from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

import jwt
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from .access import Account, Role
from .errors import ApplicationError
from .persistence import Operator, Partner

ACCOUNTS = {Role.OPERATOR: Operator, Role.PARTNER: Partner}


class TokenService:
    def __init__(self, secret: str):
        if len(secret.encode()) < 32:
            raise ValueError("The token secret is too short.")
        self.secret = secret

    def issue(self, account: Account) -> tuple[str, datetime]:
        now = datetime.now(UTC).replace(microsecond=0)
        expires_at = now + timedelta(hours=8)
        claims = {
            "iss": "voucherhub",
            "sub": str(account.account_id),
            "role": account.role.value,
            "iat": now,
            "exp": expires_at,
        }
        token = jwt.encode(claims, self.secret, algorithm="HS256")
        return token, expires_at

    def read(self, token: str) -> tuple[Role, int]:
        try:
            claims = jwt.decode(
                token,
                self.secret,
                algorithms=["HS256"],
                issuer="voucherhub",
                options={"require": ["sub", "role", "iat", "exp"]},
            )
            account_id = int(claims["sub"])
            if not 1 <= account_id <= 2**63 - 1:
                raise ValueError
            return Role(claims["role"]), account_id
        except (jwt.InvalidTokenError, TypeError, ValueError, OverflowError):
            raise ApplicationError("INVALID_TOKEN") from None


class Authentication:
    def __init__(self, tokens: TokenService):
        self.tokens = tokens
        self.passwords = PasswordHash.recommended()
        self.dummy_hash = self.passwords.hash(token_urlsafe(32))

    def login(
        self, session: Session, role: Role, login: str, password: str
    ) -> tuple[str, datetime]:
        model = ACCOUNTS[role]
        record = session.scalar(select(model).where(model.login == login))
        password_hash = record.password_hash if record else self.dummy_hash
        valid = self.passwords.verify(password, password_hash)
        if not record or not valid:
            raise ApplicationError("INVALID_CREDENTIALS")
        account = record.account()
        account.require(role)
        return self.tokens.issue(account)

    def authenticate(
        self, session: Session, token: str, required_role: Role
    ) -> Operator | Partner:
        role, account_id = self.tokens.read(token)
        record = session.get(ACCOUNTS[role], account_id)
        if record is None:
            raise ApplicationError("INVALID_TOKEN")
        record.account().require(required_role)
        return record
