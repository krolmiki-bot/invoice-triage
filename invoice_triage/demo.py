"""Offline extraction demonstration (not validation)."""
from pathlib import Path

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
    root = Path("out/generated/demo")
    display(sorted(root.glob("*/*.xml")))


if __name__ == "__main__":
    main()
