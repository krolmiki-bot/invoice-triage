"""Extraction records: missing values stay missing; no accounting decisions."""
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class Line:
    number: str | None
    description: str | None
    quantity: Decimal | None
    unit_price: Decimal | None
    net: Decimal | None
    vat: Decimal | None
    rate: str | None
    procedure: str | None = None


@dataclass(frozen=True)
class Invoice:
    number: str | None
    issue_date: str | None
    seller: str | None
    seller_nip: str | None
    buyer: str | None
    buyer_nip: str | None
    net: Decimal | None
    vat: Decimal | None
    gross: Decimal | None
    currency: str | None
    kind: str | None
    net_by_field: dict[str, Decimal]
    vat_by_field: dict[str, Decimal]
    lines: tuple[Line, ...]
    procedures: tuple[str, ...]

    confidence: dict[str, str] = field(default_factory=dict)

    @property
    def is_correction(self) -> bool:
        return bool(self.kind and self.kind.startswith("KOR"))

    @property
    def is_advance(self) -> bool:
        return self.kind in {"ZAL", "KOR_ZAL"}

    @property
    def unsupported_procedures(self) -> bool:
        return bool(self.procedures)
