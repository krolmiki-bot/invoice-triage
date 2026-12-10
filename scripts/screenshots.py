#!/usr/bin/env python3
"""Render excerpts of the local synthetic demo with headless Chrome."""
import csv
import html
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap

ROOT = Path(__file__).resolve().parents[1]
CHROME = os.environ.get(
    "CHROME_BIN", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
)

STYLE = """
* { box-sizing: border-box; }
body { margin: 0; background: #0b1220; color: #e6edf5;
       font: 16px/1.55 monospace; padding: 30px; }
main { background: #111c2d; border: 1px solid #34445c;
       border-radius: 12px; padding: 24px; }
h1 { font-size: 23px; margin: 0 0 8px; color: #f3f7fc; }
p { margin: 0 0 20px; color: #b9c8db; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; margin: 0; }
.summary { color: #86efac; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; }
th, td { padding: 12px 10px; border-bottom: 1px solid #34445c;
         text-align: left; vertical-align: top; overflow-wrap: anywhere; }
th { color: #93c5fd; background: #192941; }
td { font-size: 15px; }
"""


def render(work, name, title, subtitle, content, height):
    page = f"""<!doctype html><html lang="pl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>{STYLE}</style><main><h1>{title}</h1>
<p>{subtitle}</p>{content}</main></html>"""
    # The HTML contains only demo output, not machine-specific paths.
    if str(ROOT) in page or str(Path.home()) in page:
        raise ValueError("Unexpected local path in screenshot HTML")
    source = work / f"{name}.html"
    source.write_text(page, encoding="utf-8")
    output = ROOT / "docs" / "img" / f"{name}.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--disable-background-networking", "--disable-component-update",
            "--no-first-run", "--no-default-browser-check",
            "--host-resolver-rules=MAP * ~NOTFOUND",
            f"--user-data-dir={work / 'chrome-profile'}",
            f"--window-size=1000,{height}", f"--screenshot={output}",
            source.as_uri(),
        ],
        check=True,
    )


def main():
    demo = subprocess.run(
        ["make", "demo"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.replace(str(ROOT) + os.sep, "").replace(str(Path.home()), "~")
    lines = demo.splitlines()
    # Keep the real monthly totals, first six different exceptions and final totals.
    start = next(i for i, line in enumerate(lines) if line.startswith("Miesiąc"))
    excerpt = lines[start:start + 9]
    end = next(i for i, line in enumerate(lines) if line.startswith("Łącznie:"))
    escaped = html.escape("\n".join(
        textwrap.fill(line, width=86, subsequent_indent="  ") for line in excerpt
    ))
    footer = html.escape("\n".join(lines[end:]))
    terminal = (
        f"<pre>$ make demo\n\n{escaped}\n\n"
        f"[…] dalsze wyjątki pominięte w podglądzie\n\n"
        f'<span class="summary">{footer}</span></pre>'
    )
    with (ROOT / "out" / "wyjatki.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))[:5]
    body = "".join(
        "<tr>" + "".join(
            f"<td>{html.escape(row[key])}</td>" for key in ("plik", "sprzedawca", "powody")
        ) + "</tr>" for row in rows
    )
    table = (
        '<table><colgroup><col style="width:27%"><col style="width:19%">'
        '<col style="width:54%"></colgroup>'
        "<thead><tr><th>plik</th><th>sprzedawca</th><th>powody</th></tr></thead>"
        f"<tbody>{body}</tbody></table>"
    )
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        work = Path(tmp)
        render(work, "demo", "Invoice Triage / terminal",
               "Dane syntetyczne · fragment rzeczywistego wyniku", terminal, 690)
        render(work, "exceptions", "Invoice Triage / out/wyjatki.csv",
               "Dane syntetyczne · pierwsze 5 wierszy, wybrane kolumny", table, 650)


if __name__ == "__main__":
    main()
