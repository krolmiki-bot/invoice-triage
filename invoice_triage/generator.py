"""Synthetic-only fixtures. Ordinary generation never touches the frozen set."""
import argparse
from copy import deepcopy
from datetime import date, timedelta
import hashlib
import json
import random
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from io import BytesIO

from lxml import etree
from pypdf import PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4

NS = "http://crd.gov.pl/wzor/2025/06/25/13775/"
CONFIG = Path("config.json")
HARD = Path("data/hard")
WEIGHTS = (6, 5, 7, 2, 3, 4, 5, 6, 7)
RATES = ("23", "8", "5", "0 KR")
BUCKET = {"23": "1", "8": "2", "5": "3", "0 KR": "6_1"}


def synthetic_nip(index):
    # Artificial 999 prefix; never imported from a taxpayer register.
    while True:
        base = f"999{index:06d}"
        check = sum(int(d) * w for d, w in zip(base, WEIGHTS)) % 11
        if check != 10:
            return base + str(check)
        index += 10000


def money(value):
    return str(Decimal(value).quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def build_invoice(rng, month, index, label):
    seller_index = rng.randrange(1, 13)
    lines = []
    for j in range(rng.randint(1, 4)):
        quantity = rng.randint(1, 8)
        price = Decimal(rng.randint(100, 99999)) / 100
        net = quantity * price
        rate = RATES[(index + j) % len(RATES)]
        tax = net * Decimal(rate.split()[0]) / 100
        lines.append(dict(number=str(j + 1), description=f"Synthetic item {rng.randrange(1, 60):02}",
                          quantity=str(quantity), unit_price=money(price), net=money(net),
                          vat=money(tax), rate=rate))
    net = sum(Decimal(x["net"]) for x in lines)
    vat = sum(Decimal(x["vat"]) for x in lines)
    return dict(number=f"TEST/{label}/{month}/{index:03}", issue_date=f"{month}-{rng.randint(1,28):02}",
                seller=f"TEST Supplier {seller_index:02}", seller_nip=synthetic_nip(seller_index),
                buyer="TEST Buyer 00", buyer_nip=synthetic_nip(100), net=money(net),
                vat=money(vat), gross=money(net + vat), currency="PLN", kind="VAT",
                lines=lines, error_kind=None)


ERRORS = ("bad_sum", "bad_nip", "duplicate_batch", "duplicate_previous",
          "duplicate_xml_pdf", "bad_date", "wrong_buyer", "bad_vat",
          "unsupported_procedure", "foreign_currency", "correction")
ITEMS = ("Synthetic goods", "Synthetic consulting service", "Synthetic fuel",
         "Synthetic electricity")


def inject_error(document, error_kind=None, original=None, variant=0):
    doc = deepcopy(document)
    doc["errors"] = [] if error_kind is None else [error_kind]
    doc["expected"] = "ready" if error_kind is None else "exception"
    doc["error_kind"] = error_kind
    if error_kind == "bad_sum":
        doc["gross"] = money(Decimal(doc["gross"]) + 10)
    elif error_kind == "bad_nip":
        nip = doc["seller_nip"]
        doc["seller_nip"] = nip[:-1] + str((int(nip[-1]) + 1) % 10)
    elif error_kind in {"duplicate_batch", "duplicate_previous"}:
        issue_date = doc["issue_date"]
        doc.update(deepcopy(original))
        doc["errors"] = [error_kind]
        doc["expected"] = "exception"
        doc["error_kind"] = error_kind
        doc["issue_date"] = issue_date if error_kind == "duplicate_previous" else original["issue_date"]
    elif error_kind == "bad_date":
        doc["issue_date"] = None if variant % 2 else str(date.fromisoformat(doc["issue_date"]) - timedelta(days=32))
    elif error_kind == "wrong_buyer":
        doc["buyer_nip"] = synthetic_nip(101)
        doc["buyer"] = "TEST Buyer 01"
    elif error_kind == "bad_vat":
        line = next((x for x in doc["lines"] if x["rate"] != "0 KR"), doc["lines"][0])
        if line["rate"] == "0 KR":
            line["rate"] = "23"
        line["vat"] = money(Decimal(line["net"]) * Decimal(line["rate"].split()[0]) / 100 + 10)
        doc["vat"] = money(sum(Decimal(x["vat"]) for x in doc["lines"]))
        doc["gross"] = money(Decimal(doc["net"]) + Decimal(doc["vat"]))
    elif error_kind == "unsupported_procedure":
        doc["procedures"] = ["P_18A"]
    elif error_kind == "foreign_currency":
        doc["currency"] = "EUR"
    elif error_kind == "correction":
        doc["kind"] = "KOR"
    elif error_kind not in (None, "duplicate_xml_pdf"):
        raise ValueError(f"Unknown error kind: {error_kind}")
    return doc


def write_xml(doc, path):
    def add(parent, name, value=None, **attrs):
        node = etree.SubElement(parent, f"{{{NS}}}{name}", **attrs)
        if value is not None:
            node.text = str(value)
        return node

    root = etree.Element(f"{{{NS}}}Faktura", nsmap={None: NS})
    header = add(root, "Naglowek")
    add(header, "KodFormularza", "FA", kodSystemowy="FA (3)", wersjaSchemy="1-0E")
    add(header, "WariantFormularza", "3")
    add(header, "DataWytworzeniaFa", (doc["issue_date"] or "2026-01-01") + "T12:00:00Z")
    for party, label in (("Podmiot1", "seller"), ("Podmiot2", "buyer")):
        node = add(root, party)
        ident = add(node, "DaneIdentyfikacyjne")
        add(ident, "NIP", doc[label + "_nip"])
        add(ident, "Nazwa", doc[label])
        address = add(node, "Adres")
        add(address, "KodKraju", "PL")
        add(address, "AdresL1", "SYNTHETIC ADDRESS - NOT MAILABLE")
        if party == "Podmiot2":
            add(node, "JST", "2")
            add(node, "GV", "2")
    fa = add(root, "Fa")
    for key, value in (("KodWaluty", doc["currency"]), ("P_1", doc["issue_date"]), ("P_2", doc["number"])):
        if value is not None:
            add(fa, key, value)
    nets, vats = defaultdict(Decimal), defaultdict(Decimal)
    for line in doc["lines"]:
        nets[line["rate"]] += Decimal(line["net"])
        vats[line["rate"]] += Decimal(line["vat"])
    for rate in RATES:
        if rate in nets:
            add(fa, "P_13_" + BUCKET[rate], money(nets[rate]))
            if rate != "0 KR":
                add(fa, "P_14_" + BUCKET[rate], money(vats[rate]))
    add(fa, "P_15", doc["gross"])
    ann = add(fa, "Adnotacje")
    for key in ("P_16", "P_17", "P_18", "P_18A"):
        add(ann, key, "1" if key in doc.get("procedures", []) else "2")
    add(add(ann, "Zwolnienie"), "P_19N", "1")
    add(add(ann, "NoweSrodkiTransportu"), "P_22N", "1")
    add(ann, "P_23", "2")
    add(add(ann, "PMarzy"), "P_PMarzyN", "1")
    add(fa, "RodzajFaktury", doc["kind"])
    for line in doc["lines"]:
        row = add(fa, "FaWiersz")
        for key, value in (("NrWierszaFa", line["number"]), ("P_7", line["description"]),
                           ("P_8A", "szt"), ("P_8B", line["quantity"]), ("P_9A", line["unit_price"]),
                           ("P_11", line["net"]), ("P_11Vat", line["vat"]), ("P_12", line["rate"])):
            add(row, key, value)
    path.write_bytes(etree.tostring(root, encoding="UTF-8", xml_declaration=True, pretty_print=True))


def write_pdf(doc, path, layout="easy"):
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    c.setTitle("Synthetic invoice - not for accounting")
    c.setAuthor("Synthetic fixture")
    font = "Helvetica"

    def line(x, y, value, size=11, bold=False):
        c.setFont(font + ("-Bold" if bold else ""), size)
        c.drawString(x, y, value)

    def parties(x, y, role, prefix):
        line(x, y, role, bold=True)
        line(x, y-18, doc[prefix])
        line(x, y-36, "NIP: " + doc[prefix + "_nip"])

    def items(y):
        line(40, y, "Item", bold=True)
        line(235, y, "Qty    Unit price    Net     VAT rate", bold=True)
        c.line(40, y-6, 550, y-6)
        for i, item in enumerate(doc["lines"], 1):
            yy = y-i*23
            line(40, yy, item["description"])
            line(235, yy, f'{item["quantity"]}       {item["unit_price"]}       {item["net"]}       {item["rate"]}')

    line(40, 802, "SYNTHETIC / NOT FOR ACCOUNTING", 10, True)
    if layout == "easy":
        line(40, 760, "FAKTURA " + doc["number"], 17, True)
        line(40, 735, "Data wystawienia: " + (doc["issue_date"] or ""))
        parties(40, 700, "Sprzedawca", "seller")
        parties(40, 625, "Nabywca", "buyer")
        # Easy layout only: retain reported VAT, not a computed replacement.
        line(40, 530, "Item", bold=True)
        line(210, 530, "Qty Unit price Net VAT rate VAT amount", size=10, bold=True)
        c.line(40, 524, 550, 524)
        for i, item in enumerate(doc["lines"], 1):
            yy = 530-i*23
            line(40, yy, item["description"])
            line(210, yy, f'{item["quantity"]}  {item["unit_price"]}  {item["net"]}  {item["rate"]}  {item["vat"]}')
        for i, (label, key) in enumerate((("Netto", "net"), ("VAT", "vat"), ("Brutto", "gross"))):
            line(40, 350-i*25, f"{label}: {doc[key]} {doc['currency']}", bold=key=="gross")
        for i, rate in enumerate(sorted({item["rate"] for item in doc["lines"]})):
            bucket = [item for item in doc["lines"] if item["rate"] == rate]
            rate_net = money(sum(Decimal(item["net"]) for item in bucket))
            rate_vat = money(sum(Decimal(item["vat"]) for item in bucket))
            line(40, 255-i*20, f"Stawka {rate}: Netto {rate_net} VAT {rate_vat}")
        if "P_18A" in doc.get("procedures", ()):
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            pdfmetrics.registerFont(TTFont("EasyLato", str(Path("data/fonts/Lato-Regular.ttf"))))
            c.setFont("EasyLato", 11)
            c.drawString(40, 150, "mechanizm podzielonej płatności")
    elif layout == "columns":
        line(40, 765, "DOKUMENT SPRZEDAZY", 18, True)
        line(40, 730, "Kwota brutto: " + doc["gross"] + " PLN", 20, True)
        parties(40, 675, "Odbiorca", "buyer")
        parties(320, 675, "Wystawca", "seller")
        line(40, 585, "Nr dokumentu: " + doc["number"])
        line(40, 565, "Wystawiono: " + doc["issue_date"])
        items(505)
        line(320, 345, "Podatek: "+doc["vat"]+" PLN")
        line(320, 320, "Wartosc netto: "+doc["net"]+" PLN")
    elif layout == "ledger":
        parties(40, 765, "Dostawca", "seller")
        parties(320, 765, "Kupujacy", "buyer")
        items(665)
        for i, (key, label) in enumerate((("vat", "VAT razem"), ("gross", "Razem do zaplaty"), ("net", "Suma bez VAT"))):
            c.rect(40, 510-i*40, 510, 40)
            line(50, 524-i*40, label, bold=True)
            line(365, 524-i*40, doc[key]+" PLN")
        line(40, 340, "Identyfikator: "+doc["number"], 15, True)
        line(40, 315, "Data dokumentu: "+doc["issue_date"])
    else:
        line(40, 765, doc["number"], 19, True)
        line(40, 740, "FAKTURA VAT | "+doc["issue_date"])
        c.rect(40, 585, 510, 110)
        parties(55, 670, "NABYWCA", "buyer")
        parties(320, 670, "SPRZEDAWCA", "seller")
        line(55, 600, "PLN | Do zaplaty: "+doc["gross"], 16, True)
        line(40, 550, "Bez podatku / "+doc["net"]+"    Podatek / "+doc["vat"])
        items(495)
    line(40, 75, "Rodzaj: " + doc["kind"] + " | Waluta: " + doc["currency"])
    c.showPage()
    c.save()
    # Strip optional timestamp metadata; keep only synthetic document information.
    writer = PdfWriter(clone_from=path)
    writer.metadata = None
    writer.add_metadata({"/Title": "Synthetic invoice - not for accounting",
                         "/Author": "Synthetic fixture"})
    buffer = BytesIO()
    writer.write(buffer)
    path.write_bytes(buffer.getvalue())


def write_truth(folder, docs):
    (folder / "truth.jsonl").write_text("".join(json.dumps(d, sort_keys=True, ensure_ascii=False)+"\n" for d in docs), encoding="utf-8")


def generate(output=Path("out/generated"), config=None, *, with_errors=True):
    cfg = config or json.loads(CONFIG.read_text())
    rng = random.Random(cfg["seed"])
    batches = [(f"demo/{month}", month, cfg["demo_count_per_month"], "DEMO") for month in cfg["demo_months"]]
    if with_errors:
        batches.append(("measurement-prior", cfg["measurement_prior_month"], 5, "PRIOR"))
    batches.append(("measurement", cfg["measurement_month"], cfg["measurement_count"], "MEASURE"))
    counts = []
    prior = {}
    for batch, month, count, label in batches:
        folder = output / batch
        folder.mkdir(parents=True, exist_ok=True)
        # Only remove generated fixture files, never unrelated files or registry.
        for pattern in ("invoice-*.xml", "invoice-*.pdf"):
            for path in folder.glob(pattern):
                path.unlink()
        docs = []
        for i in range(count):
            doc = build_invoice(rng, month, i+1, label)
            if with_errors:
                # All lines of a sample use one category; mix categories across invoices.
                for j, line in enumerate(doc["lines"]):
                    line["description"] = ITEMS[i % len(ITEMS)] + f" {j+1:02}"
            error = None
            if with_errors and label in {"DEMO", "MEASURE"}:
                repetitions = 5 if label == "MEASURE" else 1
                offset = i - 5
                if 0 <= offset < len(ERRORS) * repetitions:
                    error = ERRORS[offset % len(ERRORS)]
                    if error == "duplicate_previous" and label not in prior:
                        error = None
            original = None
            if error == "duplicate_batch":
                original = docs[(i - 5) // len(ERRORS)]
            elif error == "duplicate_previous":
                original = prior[label][(i - 5) // len(ERRORS)]
            doc = inject_error(doc, error, original, i // len(ERRORS))
            stem = f"invoice-{i+1:03}"
            doc["files"] = [stem+".xml"]
            write_xml(doc, folder / doc["files"][0])
            if i % cfg["pdf_every"] == 0 or error == "duplicate_xml_pdf":
                doc["files"].append(stem+".pdf")
                write_pdf(doc, folder / doc["files"][-1])
            # PDF alternatives are standalone fixtures except explicitly designated
            # cross-format duplicate inputs. XML remains the primary representation.
            doc["file_expected"] = {f: doc["expected"] for f in doc["files"]}
            doc["file_errors"] = {f: list(doc["errors"]) for f in doc["files"]}
            if error == "duplicate_xml_pdf":
                doc["file_expected"][doc["files"][0]] = "ready"
                doc["file_errors"][doc["files"][0]] = []
                doc["file_expected"][doc["files"][1]] = "exception"
            docs.append(doc)
        write_truth(folder, docs)
        if label == "DEMO":
            prior[label] = docs[:5]
        elif label == "PRIOR":
            prior["MEASURE"] = docs[:5]
        counts.append((batch, len(docs), sum(len(d["files"])-1 for d in docs)))
    return counts


def folder_digest(folder, suffixes=None):
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and
                       (suffixes is None or p.suffix in suffixes)):
        digest.update(path.relative_to(folder).as_posix().encode()+b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def freeze_hard():
    if HARD.exists():
        raise FileExistsError("Frozen set already exists. Refusing to overwrite.")
    HARD.mkdir(parents=True)
    cfg = json.loads(CONFIG.read_text())
    rng = random.Random(cfg["seed"] + 1)
    docs = []
    for i in range(cfg["hard_count"]):
        doc = build_invoice(rng, cfg["measurement_month"], i+1, "HARD")
        doc["files"] = [f"hard-{i+1:03}.pdf"]
        write_pdf(doc, HARD / doc["files"][0], ("columns", "ledger", "boxed")[i % 3])
        docs.append(doc)
    write_truth(HARD, docs)
    HARD.with_suffix(".sha256").write_text(folder_digest(HARD)+"\n")
    print("Frozen hard PDFs:", len(docs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze-hard", action="store_true")
    args = parser.parse_args()
    if args.freeze_hard:
        freeze_hard()
    else:
        for batch, xml, pdf in generate():
            print(f"{batch}: {xml} XML, {pdf} PDF")
        print("XML + truth SHA-256:", folder_digest(Path("out/generated"), {".xml", ".jsonl"}))
