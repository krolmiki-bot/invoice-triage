"""Opt-in download of the official schema; normal tests never use network."""
from pathlib import Path
from urllib.request import urlopen

from lxml import etree

CACHE = Path(".cache/schema")
BASE = "https://crd.gov.pl/xml/schematy/dziedzinowe/mf/2022/01/05/eD/DefinicjeTypy/"
URLS = (
    "https://crd.gov.pl/wzor/2025/06/25/13775/schemat.xsd",
    BASE + "StrukturyDanych_v10-0E.xsd",
    BASE + "ElementarneTypyDanych_v10-0E.xsd",
    BASE + "KodyKrajow_v10-0E.xsd",
)


class LocalSchemaResolver(etree.Resolver):
    def resolve(self, url, public_id, context):
        for source in URLS:
            if url in {source, source.replace("https:", "http:"), Path(source).name}:
                return self.resolve_filename(str(CACHE / Path(source).name), context)
        raise OSError("Unknown schema dependency")


def load_schema():
    if not all((CACHE / Path(url).name).is_file() for url in URLS):
        return None
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    parser.resolvers.add(LocalSchemaResolver())
    # Open the root explicitly so the resolver is restricted to known imports.
    with (CACHE / "schemat.xsd").open("rb") as stream:
        tree = etree.parse(stream, parser)
    return etree.XMLSchema(tree)


def fetch():
    CACHE.mkdir(parents=True, exist_ok=True)
    for url in URLS:
        with urlopen(url, timeout=30) as response:
            data = response.read(4 * 1024 * 1024 + 1)
        if len(data) > 4 * 1024 * 1024:
            raise ValueError("Schema download too large")
        (CACHE / Path(url).name).write_bytes(data)
    assert load_schema() is not None
    print("Official FA(3) schema cached locally.")


if __name__ == "__main__":
    fetch()
