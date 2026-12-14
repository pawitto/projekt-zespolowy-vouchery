from dataclasses import dataclass
from enum import StrEnum

from .errors import ApplicationError


class Role(StrEnum):
    PARTNER = "partner"
    OPERATOR = "operator"


@dataclass(frozen=True, slots=True)
class Account:
    role: Role
    account_id: int
    active: bool

    def __post_init__(self) -> None:
        if not isinstance(self.role, Role) or type(self.active) is not bool:
            raise ValueError("Invalid account.")
        if type(self.account_id) is not int or self.account_id < 1:
            raise ValueError("Invalid account identity.")

    def require(self, expected: Role) -> None:
        if not self.active:
            raise ApplicationError("ACCOUNT_INACTIVE")
        if self.role is not expected:
            raise ApplicationError("ROLE_FORBIDDEN")

    def require_own_voucher(self, partner_id: int | None) -> None:
        self.require(Role.PARTNER)
        if self.account_id != partner_id:
            raise ApplicationError("VOUCHER_NOT_FOUND")

    @property
    def scope(self) -> str:
        self.require(self.role)
        return f"{self.role.value}:{self.account_id}"
