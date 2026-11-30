#!/usr/bin/env python3
"""Render a Markdown report to PDF with the local Microsoft Edge (headless).

Usage:
    python labs/render-pdf.py labs/lab05-performance/README.md
    python labs/render-pdf.py labs/lab04-security/README.md -o out/Lab04.pdf
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]

CSS = """
@page { size: A4; margin: 16mm 14mm; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.45;
       color: #1f2328; max-width: 100%; }
h1 { font-size: 20pt; border-bottom: 2px solid #1f8a5b; padding-bottom: 6px; }
h2 { font-size: 14pt; margin-top: 18px; border-bottom: 1px solid #d0d7de; padding-bottom: 3px; }
h3 { font-size: 12pt; margin-top: 14px; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 9pt; }
th, td { border: 1px solid #d0d7de; padding: 4px 6px; text-align: left; vertical-align: top; }
th { background: #f2f5f3; }
tr:nth-child(even) td { background: #fafbfc; }
code { background: #f2f4f6; padding: 1px 4px; border-radius: 3px; font-family: Consolas, monospace; font-size: 9pt; }
pre { background: #f6f8fa; border: 1px solid #d0d7de; border-radius: 5px; padding: 8px;
      white-space: pre-wrap; font-size: 8.5pt; }
img { max-width: 100%; height: auto; }
blockquote { border-left: 4px solid #1f8a5b; margin-left: 0; padding-left: 10px; color: #4a555e; }
"""


def find_edge() -> Path:
    for candidate in EDGE_CANDIDATES:
        if candidate.exists():
            return candidate
    raise SystemExit("No se encontro Microsoft Edge en las rutas esperadas.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("markdown_file", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=None)
    args = parser.parse_args()

    source = args.markdown_file.resolve()
    if not source.exists():
        raise SystemExit(f"No existe {source}")
    output = (args.output or source.with_suffix(".pdf")).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    body = markdown.markdown(
        source.read_text(encoding="utf-8"),
        extensions=["tables", "fenced_code", "sane_lists"],
    )
    base = source.parent.as_uri() + "/"
    html = (
        "<!doctype html><html lang='es'><head><meta charset='utf-8'>"
        f"<base href='{base}'><style>{CSS}</style></head><body>{body}</body></html>"
    )

    handle = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
    handle.write(html)
    handle.close()
    html_path = Path(handle.name)

    edge = find_edge()
    command = [
        str(edge),
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        "--virtual-time-budget=5000",
        f"--print-to-pdf={output}",
        html_path.as_uri(),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    html_path.unlink(missing_ok=True)
    if result.returncode != 0 or not output.exists():
        sys.stderr.write(result.stdout + "\n" + result.stderr + "\n")
        raise SystemExit(f"Edge no pudo generar {output}")
    print(f"PDF: {output} ({output.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
