import hashlib
import json
from dataclasses import dataclass
from typing import Self
from uuid import UUID

from .access import Account, Role
from .errors import ApplicationError

WRITE_ROLES = {
    "purchaseOnline": None,
    "sellOnsite": Role.PARTNER,
    "redeemVoucher": Role.PARTNER,
    "cancelPurchase": Role.PARTNER,
    "syncCatalog": Role.OPERATOR,
    "createPackage": Role.OPERATOR,
}


@dataclass(frozen=True, slots=True)
class RequestIdentity:
    scope: str
    request_key: UUID
    operation: str
    request_hash: str

    @classmethod
    def for_post(
        cls,
        account: Account | None,
        request_key: UUID,
        operation: str,
        path: str,
        body: dict | None,
    ) -> Self:
        role = WRITE_ROLES[operation]
        if role is None:
            scope = "public:www"
        else:
            if account is None:
                raise ApplicationError("NOT_AUTHENTICATED")
            account.require(role)
            scope = account.scope
        data = json.dumps(
            ["POST", path, body],
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        return cls(scope, request_key, operation, hashlib.sha256(data).hexdigest())

    @property
    def lock_id(self) -> int:
        value = hashlib.sha256(self.scope.encode() + self.request_key.bytes).digest()
        return int.from_bytes(value[:8], "big", signed=True)

    def require_same_request(self, previous: Self) -> None:
        if self != previous:
            raise ApplicationError("IDEMPOTENCY_CONFLICT")
