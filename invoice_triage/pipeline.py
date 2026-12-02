"""Route each explicitly supplied document exactly once; no truth dependency."""
import csv
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from .categories import categorize
from .models import Invoice
from .model_pdf import read_model_pdf
from .pdf_reader import read_pdf
from .rules import Reason, identity, validate
from .xml_reader import ReadError, read_xml


@dataclass(frozen=True)
class Outcome:
    file: str
    invoice: Invoice | None
    category: str
    reasons: tuple[Reason, ...]

    @property
    def ready(self):
        return not self.reasons


def process_batch(paths, month, registry, config, categories, *, model=None, use_model_pdf=True):
    outcomes = []
    seen = {}
    for path in sorted(paths, key=lambda p: (p.suffix.lower() != ".xml", p.name)):
        file = f"{month}/{path.name}"
        invoice = None
        category = "?"
        reasons = []
        if path.suffix.lower() not in {".xml", ".pdf"}:
            reasons.append(Reason("unsupported_format", "Odczyt tego formatu nie jest jeszcze obsługiwany."))
        else:
            try:
                invoice = read_xml(path) if path.suffix.lower() == ".xml" else (read_model_pdf(path, model) if model is not None and use_model_pdf else read_pdf(path))
            except (ReadError, OSError) as exc:
                message = str(exc) if isinstance(exc, ReadError) else "Nie można odczytać pliku."
                reasons.append(Reason("read_error", message.rstrip(".") + "."))
        if invoice is not None:
            reasons.extend(validate(invoice, month, config["buyer_nip"], Decimal(config["tolerance"])))
            category = categorize(invoice, categories, model)
            if category == "?":
                reasons.append(Reason("unknown_category", "Kategoria nieustalona."))
            key = identity(invoice)
            if key:
                if key in seen:
                    reasons.append(Reason("duplicate_batch", f"Ta sama faktura występuje już w paczce (plik {seen[key]})."))
                    if Path(seen[key]).suffix.lower() != path.suffix.lower():
                        reasons.append(Reason("duplicate_xml_pdf", "Ta sama faktura występuje jako XML i PDF."))
                else:
                    seen[key] = file
                prior = registry.previous(key, month)
                if prior:
                    reasons.append(Reason("duplicate_previous",
                                          f"Ta sama faktura była już w paczce {prior[0]} (plik {prior[1]})."))
        outcomes.append(Outcome(file, invoice, category, tuple(reasons)))
    registry.save(month, seen)
    return outcomes


def safe_cell(value):
    # Prevent spreadsheet formula interpretation of externally supplied strings.
    value = "" if value is None else str(value)
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def write_outputs(outcomes, mapping, output=Path("out")):
    output.mkdir(parents=True, exist_ok=True)
    if not mapping or not set(mapping.values()) <= ({"file", "category"} | set(Invoice.__dataclass_fields__)):
        raise ValueError("Unsupported output mapping")
    with (output / "gotowe.csv").open("w", encoding="utf-8", newline="") as ready, \
         (output / "wyjatki.csv").open("w", encoding="utf-8", newline="") as exception:
        good = csv.writer(ready)
        bad = csv.writer(exception)
        good.writerow(mapping)
        bad.writerow(["plik", "numer", "sprzedawca", "powody"])
        for item in outcomes:
            if item.ready:
                fields = {"file": item.file, "category": item.category}
                good.writerow([safe_cell(fields[key] if key in fields else getattr(item.invoice, key))
                               for key in mapping.values()])
            else:
                bad.writerow([safe_cell(value) for value in
                              (item.file, item.invoice.number if item.invoice else None,
                               item.invoice.seller if item.invoice else None,
                               " ".join(reason.message for reason in item.reasons))])
