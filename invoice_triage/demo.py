"""Offline triage demonstration."""
from pathlib import Path
import json

from .pipeline import process_batch, write_outputs
from .registry import Registry

from .generator import generate
from .xml_reader import ReadError, read_xml


def display(paths):
    print("File | Number | Seller | NIP | Net | VAT | Gross | Kind")
    received = success = 0
    for path in paths:
        received += 1
        try:
            inv = read_xml(path)
        except (ReadError, OSError) as exc:
            print(f"{path.name} | READ ERROR: {exc}")
            continue
        print(" | ".join(str(x) for x in (path.name, inv.number, inv.seller, inv.seller_nip,
                                          inv.net, inv.vat, inv.gross, inv.kind)))
        success += 1
    print(f"Input documents: {received}")
    print(f"Read documents: {success}")
    return received, success


def main():
    generate()
    cfg = json.loads(Path("config.json").read_text())
    categories = json.loads(Path(cfg["categories"]).read_text())
    mapping = json.loads(Path(cfg["mapping"]).read_text())
    root = Path("out/generated/demo")
    outcomes = []
    with Registry(Path(cfg["registry"])) as registry:
        print("Miesiąc | Wejścia | Gotowe | Wyjątki")
        for month in cfg["demo_months"]:
            batch = root / month
            paths = [p for p in batch.iterdir() if p.suffix.lower() in {".xml", ".pdf"}]
            results = process_batch(paths, month, registry, cfg, categories)
            ready = sum(x.ready for x in results)
            print(f"{month} | {len(results)} | {ready} | {len(results)-ready}")
            outcomes.extend(results)
    for item in outcomes:
        if not item.ready:
            reasons = sorted(item.reasons, key=lambda reason: not reason.code.startswith("duplicate_"))
            summary = " ".join(reason.message for reason in reasons[:2])
            if len(reasons) > 2:
                summary += f" (+{len(reasons)-2} więcej w out/wyjatki.csv)"
            print(f"{item.file}: {summary}")
    ready = sum(x.ready for x in outcomes)
    print(f"Łącznie: {len(outcomes)} = {ready} gotowych + {len(outcomes)-ready} wyjątków")
    write_outputs(outcomes, mapping)
    print("CSV: out/gotowe.csv, out/wyjatki.csv")


if __name__ == "__main__":
    main()
