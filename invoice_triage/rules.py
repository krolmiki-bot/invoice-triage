"""Conservative accounting checks on extracted fields only."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re

from .models import Invoice


@dataclass(frozen=True)
class Reason:
    code: str
    message: str


def normalize_nip(value):
    return re.sub(r"[ -]", "", value or "")


def valid_nip(value):
    nip = normalize_nip(value)
    return bool(re.fullmatch(r"[0-9]{10}", nip) and
                sum(int(d) * w for d, w in zip(nip, (6, 5, 7, 2, 3, 4, 5, 6, 7))) % 11 == int(nip[-1]))


def identity(invoice):
    number = " ".join((invoice.number or "").split()).casefold()
    nip = normalize_nip(invoice.seller_nip)
    return (nip, number) if number and valid_nip(nip) else None


def validate(inv: Invoice, month: str, buyer_nip: str, tolerance: Decimal):
    reasons = []

    def add(code, message):
        reasons.append(Reason(code, message + "."))

    def compare(code, description, left, right):
        if left is None or right is None:
            add("missing_amount" if inv.confidence else code, f"Brak kwoty do kontroli: {description}")
        elif abs(left - right) > tolerance:
            add(code, f"{description}: {left:.2f} ≠ {right:.2f}")

    names = {"number": "numeru", "issue_date": "daty wystawienia", "seller": "nazwy sprzedawcy",
             "buyer": "nazwy nabywcy", "seller_nip": "NIP sprzedawcy", "buyer_nip": "NIP nabywcy",
             "net": "kwoty netto", "vat": "kwoty VAT", "gross": "kwoty brutto", "currency": "waluty",
             "kind": "rodzaju dokumentu", "lines": "kwot i stawek pozycji", "rate_totals": "sum według stawek VAT", "procedures": "procedur VAT"}
    if inv.confidence:
        for field, label in names.items():
            if inv.confidence.get(field) != "high":
                add("uncertain_pdf", f"Nie udało się pewnie odczytać {label} z PDF")
    if not inv.number:
        add("missing_number", "Brak numeru faktury")
    if not inv.seller or not inv.buyer:
        add("missing_party", "Brak nazwy sprzedawcy lub nabywcy")
    if not valid_nip(inv.seller_nip):
        add("bad_nip", f"NIP sprzedawcy {inv.seller_nip or '?'} nie ma poprawnej sumy kontrolnej")
    if normalize_nip(inv.buyer_nip) != normalize_nip(buyer_nip):
        add("wrong_buyer", f"NIP nabywcy {inv.buyer_nip or '?'} ≠ NIP klienta {buyer_nip}")
    try:
        parsed = date.fromisoformat(inv.issue_date or "")
        if parsed.isoformat()[:7] != month:
            raise ValueError
    except ValueError:
        add("bad_date", f"Data {inv.issue_date or '?'} nie należy do okresu paczki {month}")
    if inv.currency != "PLN":
        add("foreign_currency", f"Waluta {inv.currency or '?'} nie jest obsługiwana (oczekiwano PLN)")
    if inv.is_correction:
        add("correction", f"Korekta ({inv.kind}) wymaga sprawdzenia przez człowieka")
    elif inv.kind != "VAT":
        add("unsupported_kind", f"Rodzaj dokumentu {inv.kind or '?'} nie jest obsługiwany")
    if inv.procedures:
        add("unsupported_procedure", f"Nieobsługiwane procedury VAT: {', '.join(inv.procedures)}")
    compare("bad_sum", "Netto + VAT a brutto",
            inv.net + inv.vat if inv.net is not None and inv.vat is not None else None, inv.gross)
    if not inv.lines:
        add("missing_amount" if inv.confidence else "bad_sum", "Brak pozycji do kontroli sumy")
    else:
        for field in ("net", "vat"):
            values = [getattr(line, field) for line in inv.lines]
            compare("bad_sum", f"Suma pozycji {field} a dokument",
                    sum(values, Decimal(0)) if None not in values else None, getattr(inv, field))
        amounts = [line.net + line.vat if line.net is not None and line.vat is not None else None
                   for line in inv.lines]
        compare("bad_sum", "Suma pozycji brutto a dokument",
                sum(amounts, Decimal(0)) if None not in amounts else None, inv.gross)
    if inv.confidence and inv.confidence.get("rate_totals") == "high":
        for rate, declared_net in inv.net_by_field.items():
            group = [line for line in inv.lines if line.rate == rate]
            compare("bad_sum", f"Netto pozycji dla stawki {rate} a podsumowanie",
                    sum((line.net for line in group), Decimal(0)) if all(line.net is not None for line in group) else None,
                    declared_net)
            compare("bad_vat", f"VAT pozycji dla stawki {rate} a podsumowanie",
                    sum((line.vat for line in group), Decimal(0)) if all(line.vat is not None for line in group) else None,
                    inv.vat_by_field.get(rate))
        compare("bad_sum", "Suma netto według stawek a dokument", sum(inv.net_by_field.values(), Decimal(0)), inv.net)
        compare("bad_vat", "Suma VAT według stawek a dokument", sum(inv.vat_by_field.values(), Decimal(0)), inv.vat)
    rates = {"23": Decimal(23), "8": Decimal(8), "5": Decimal(5), "0 KR": Decimal(0)}
    for line in inv.lines:
        if line.rate not in rates:
            add("bad_vat", f"Pozycja {line.number or '?'}: nieobsługiwana stawka VAT {line.rate or '?'}")
        elif line.net is None:
            add("missing_amount" if inv.confidence else "bad_vat", f"Pozycja {line.number or '?'}: brak netto do kontroli VAT")
        else:
            expected = (line.net * rates[line.rate] / 100).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
            compare("bad_vat", f"Pozycja {line.number or '?'}: VAT dla stawki {line.rate} a wykazany VAT",
                    expected, line.vat)
    return reasons
