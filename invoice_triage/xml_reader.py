"""Bounded local XML extraction, without external resource resolution."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

from lxml import etree

from .models import Invoice, Line

MAX_BYTES = 5 * 1024 * 1024


class ReadError(ValueError):
    """A document cannot be extracted safely; message is suitable for triage."""


def _children(node, name):
    return [x for x in node if isinstance(x.tag, str) and etree.QName(x).localname == name] if node is not None else []


def _one(node, name):
    matches = _children(node, name)
    if len(matches) > 1:
        raise ReadError(f"Powtórzone pole XML: {name}")
    return matches[0] if matches else None


def _text(node, name):
    element = _one(node, name)
    if element is None:
        return None
    if len(element):
        raise ReadError(f"Nieoczekiwana struktura pola: {name}")
    return (element.text or "").strip() or None


def _decimal(value):
    if value is None:
        return None
    try:
        result = Decimal(value)
        if not result.is_finite() or abs(result) > Decimal("1e18") or result.as_tuple().exponent < -12:
            raise InvalidOperation
        return result
    except InvalidOperation:
        raise ReadError("Nieprawidłowa wartość liczbowa XML") from None


def _money_fields(fa, prefix):
    names = {etree.QName(x).localname for x in fa if isinstance(x.tag, str)}
    return {name: value for name in sorted(names)
            if re.fullmatch(prefix + r"_\d+(?:_\d+)?", name)
            and (value := _decimal(_text(fa, name))) is not None}


def read_xml(path: Path) -> Invoice:
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ReadError("Plik XML przekracza limit rozmiaru")
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False,
                             dtd_validation=False, huge_tree=False)
    try:
        root = etree.fromstring(raw, parser)
    except etree.XMLSyntaxError:
        raise ReadError("Niepoprawny XML lub niedozwolona encja") from None
    if root.getroottree().docinfo.doctype or any(isinstance(x, etree._Entity) for x in root.iter()):
        raise ReadError("Niedozwolone DOCTYPE lub encje XML")
    if etree.QName(root).localname != "Faktura":
        raise ReadError("Nieznany typ dokumentu XML")
    fa = _one(root, "Fa")
    if fa is None:
        raise ReadError("Brak sekcji Fa")
    seller = _one(_one(root, "Podmiot1"), "DaneIdentyfikacyjne")
    buyer = _one(_one(root, "Podmiot2"), "DaneIdentyfikacyjne")
    nets, vats = _money_fields(fa, "P_13"), _money_fields(fa, "P_14")
    # Domestic zero-rate sales are standard in FA(3); other special buckets are flagged.
    procedures = [key for key, value in nets.items()
                  if value and key not in {"P_13_1", "P_13_2", "P_13_3", "P_13_6_1"}]
    annotations = _one(fa, "Adnotacje")
    if annotations is not None:
        for element in annotations.iter():
            if isinstance(element.tag, str):
                name = etree.QName(element).localname
                if name in {"P_16", "P_17", "P_18", "P_18A", "P_19", "P_22", "P_23", "P_PMarzy"} and element.text == "1":
                    procedures.append(name)
    lines = tuple(Line(_text(x, "NrWierszaFa"), _text(x, "P_7"),
                       _decimal(_text(x, "P_8B")), _decimal(_text(x, "P_9A")),
                       _decimal(_text(x, "P_11")), _decimal(_text(x, "P_11Vat")),
                       _text(x, "P_12"), _text(x, "Procedura"))
                  for x in _children(fa, "FaWiersz"))
    procedures.extend(x.procedure for x in lines if x.procedure)
    for name in ("FP", "TP"):
        if _text(fa, name) == "1":
            procedures.append(name)
    missing_tax = any(key in nets and key.replace("P_13", "P_14") not in vats
                      for key in ("P_13_1", "P_13_2", "P_13_3", "P_13_4", "P_13_5"))
    return Invoice(_text(fa, "P_2"), _text(fa, "P_1"), _text(seller, "Nazwa"),
                   _text(seller, "NIP"), _text(buyer, "Nazwa"), _text(buyer, "NIP"),
                   sum(nets.values(), Decimal(0)) if nets else None,
                   sum(vats.values(), Decimal(0)) if (vats or nets) and not missing_tax else None,
                   _decimal(_text(fa, "P_15")), _text(fa, "KodWaluty"),
                   _text(fa, "RodzajFaktury"), nets, vats, lines, tuple(sorted(set(procedures))))
