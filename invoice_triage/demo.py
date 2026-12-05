"""Offline triage demonstration."""
from argparse import ArgumentParser
from pathlib import Path
import json

from .paths import CONFIG, CONFIG_DIR, MODEL_CONFIG
from .pipeline import process_batch, write_outputs
from .registry import Registry
from .llm import enabled_model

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
    parser = ArgumentParser(description="Synthetic invoice triage demo")
    parser.add_argument("--model-category", action="store_true")
    args = parser.parse_args()
    model = None
    if args.model_category:
        model = enabled_model(json.loads(MODEL_CONFIG.read_text()))
        if model is None:
            print("Model category: not enabled (ANTHROPIC_API_KEY unavailable); using rules.")
    generate()
    cfg = json.loads(CONFIG.read_text())
    categories = json.loads((CONFIG_DIR / cfg["categories"]).read_text())
    mapping = json.loads((CONFIG_DIR / cfg["mapping"]).read_text())
    root = Path("out/generated/demo")
    outcomes = []
    with Registry(Path(cfg["registry"])) as registry:
        print("Miesiąc | Wejścia | Gotowe | Wyjątki")
        for month in cfg["demo_months"]:
            batch = root / month
            paths = [p for p in batch.iterdir() if p.suffix.lower() in {".xml", ".pdf"}]
            results = process_batch(paths, month, registry, cfg, categories, model=model, use_model_pdf=False)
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
    if model is not None:
        print(json.dumps(model.summary(), indent=2))


if __name__ == "__main__":
    main()
