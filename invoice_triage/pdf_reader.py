"""Local, conservative text-layer extraction; no fixture or truth dependencies."""
from decimal import Decimal
from pathlib import Path
import re

from pypdf import PdfReader

from .models import Invoice, Line
from .xml_reader import MAX_BYTES, ReadError

AMOUNT = r"-?\d{1,15}(?:[.,]\d{2})"
MONEY = AMOUNT + r"(?:\s+[A-Z]{3})?"
NIP = r"\d(?:[ -]?\d){9}"


def read_pdf(path: Path) -> Invoice:
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ReadError("Plik PDF przekracza limit rozmiaru")
        reader = PdfReader(path)
        if reader.is_encrypted or len(reader.pages) > 10:
            raise ReadError("Zaszyfrowany PDF lub przekroczony limit stron")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except ReadError:
        raise
    except Exception:
        raise ReadError("Nie można bezpiecznie odczytać PDF") from None
    if not text.strip():
        raise ReadError("PDF nie zawiera warstwy tekstowej")
    if len(text) > 100_000:
        raise ReadError("Przekroczony limit tekstu PDF")
    rows = [row.strip() for row in text.splitlines() if row.strip()]
    confidence = {}

    def field(name, candidates, pattern, convert=lambda x: x):
        values = [x.strip() for x in candidates]
        if not values:
            confidence[name] = "missing"
        elif any(not re.fullmatch(pattern, x, re.I) for x in values):
            confidence[name] = "low"
        else:
            parsed = {convert(x) for x in values}
            if len(parsed) == 1:
                confidence[name] = "high"
                return parsed.pop()
            confidence[name] = "low"
        return None

    def labels(pattern):
        return [m.group(1) for row in rows
                if (m := re.fullmatch(r"(?:" + pattern + r")\s*:\s*(.*)", row, re.I))]

    number = field("number", labels(r"(?:Numer faktury|Nr faktury|Invoice number)") +
                   [m.group(1) for row in rows if (m := re.fullmatch(r"FAKTURA\s+(\S+)", row, re.I))],
                   r"[\w./-]{1,100}")
    issue_date = field("issue_date", labels(r"(?:Data wystawienia|Issue date)"), r"\d{4}-\d{2}-\d{2}")
    party_values = {"seller": [], "buyer": [], "seller_nip": [], "buyer_nip": []}
    for role, label in (("seller", "Sprzedawca"), ("buyer", "Nabywca")):
        party_values[role].extend(labels(label))
        party_values[role + "_nip"].extend(labels(label + " NIP|NIP " + label.lower()))
        for i, row in enumerate(rows):
            if row.casefold() == label.casefold() and i + 2 < len(rows):
                match = re.fullmatch(r"NIP:\s*(.*)", rows[i+2], re.I)
                if match:
                    party_values[role].append(rows[i+1])
                    party_values[role+"_nip"].append(match.group(1))
    seller = field("seller", party_values["seller"], r"[^:\n]{1,150}")
    buyer = field("buyer", party_values["buyer"], r"[^:\n]{1,150}")
    seller_nip = field("seller_nip", party_values["seller_nip"], NIP, lambda x: re.sub(r"[ -]", "", x))
    buyer_nip = field("buyer_nip", party_values["buyer_nip"], NIP, lambda x: re.sub(r"[ -]", "", x))

    def decimal(value):
        return Decimal(value.replace(",", "."))

    currencies = []
    def total(name, pattern):
        values = labels(pattern)
        for value in values:
            if re.fullmatch(MONEY, value) and len(value.split()) == 2:
                currencies.append(value.split()[1])
        return field(name, values, MONEY, lambda x: decimal(x.split()[0]))

    net = total("net", r"(?:Netto|Kwota netto|Total net)")
    vat = total("vat", r"(?:VAT|Kwota VAT|Total VAT)")
    gross = total("gross", r"(?:Brutto|Kwota brutto|Razem do zapłaty|Do zapłaty|Suma|Total gross)")
    kind_values = labels("Rodzaj")
    currency_values = labels("Waluta")
    for row in rows:
        if m := re.fullmatch(r"Rodzaj:\s*(\S+)\s*\|\s*Waluta:\s*(\S+)", row, re.I):
            kind_values.remove(row.split(":", 1)[1].strip())
            kind_values.append(m.group(1))
            currency_values.append(m.group(2))
    currency = field("currency", currencies + currency_values, r"[A-Z]{3}", str.upper)
    kind = field("kind", kind_values, r"[A-Z_]{2,20}", str.upper)
    # Only accept explicitly labelled items, not VAT computed from the rate.
    # A missing reported line VAT cannot independently verify the reported VAT.
    lines = []
    headers = [i for i, row in enumerate(rows) if row == "Item"]
    if len(headers) == 1 and headers[0]+1 < len(rows):
        i = headers[0]+1
        header = " ".join(rows[i].split())
        explicit_vat = header == "Qty Unit price Net VAT rate VAT amount"
        if explicit_vat or header == "Qty Unit price Net VAT rate":
            i += 1
            pattern = rf"(\d+)\s+({AMOUNT})\s+({AMOUNT})\s+(\d+|0 KR)"
            if explicit_vat:
                pattern += rf"\s+({AMOUNT})"
            while i+1 < len(rows):
                match = re.fullmatch(pattern, rows[i+1])
                if match is None or ":" in rows[i]:
                    break
                qty, price, line_net, rate = match.groups()[:4]
                lines.append(Line(str(len(lines)+1), rows[i], Decimal(qty), decimal(price),
                                  decimal(line_net), decimal(match.group(5)) if explicit_vat else None, rate))
                i += 2
            # Reject partial tables: the first subsequent line must be a recognised total.
            if i == len(rows) or not re.match(r"(?:Netto|Kwota netto|Total net)\s*:", rows[i], re.I):
                lines = []
    confidence["lines"] = ("high" if lines and all(line.vat is not None for line in lines)
                           else "low" if lines else "missing")
    # Independent declared totals by rate, not inferred from line arithmetic.
    nets, vats = {}, {}
    rate_rows = [row for row in rows if re.match(r"Stawka\s", row, re.I)]
    rate_valid = bool(rate_rows)
    for row in rate_rows:
        match = re.fullmatch(rf"Stawka (\d+|0 KR): Netto ({AMOUNT}) VAT ({AMOUNT})", row, re.I)
        if not match or match.group(1) in nets:
            rate_valid = False
            continue
        rate, rate_net, rate_vat = match.groups()
        nets[rate] = decimal(rate_net)
        vats[rate] = decimal(rate_vat)
    rate_valid = rate_valid and set(nets) == {line.rate for line in lines}
    confidence["rate_totals"] = "high" if rate_valid else "low" if rate_rows else "missing"

    annotations = labels(r"(?:Procedura VAT|VAT procedure)")
    phrases = ("odwrotne obciążenie", "mechanizm podzielonej płatności",
               "procedura marży", "metoda kasowa", "samofakturowanie")
    for row in rows:
        for phrase in phrases:
            if phrase in row.casefold():
                annotations.append(row)
                break
    procedures = tuple(dict.fromkeys(value for value in annotations if value.casefold() != "none"))
    # Statutory annotations are required when applicable. Only infer absence
    # when the other required fields, including the rate table, are unambiguous.
    complete = all(value == "high" for value in confidence.values()) and not any(char in text for char in ("\x00", "\ufffd"))
    confidence["procedures"] = ("high" if procedures and all(procedures) else
                                "high" if not annotations and complete else
                                "high" if annotations == ["none"] else "low" if annotations else "missing")
    return Invoice(number, issue_date, seller, seller_nip, buyer, buyer_nip,
                   net, vat, gross, currency, kind, nets, vats, tuple(lines), procedures, confidence)
