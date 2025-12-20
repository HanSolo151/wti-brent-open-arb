"""Render research_paper_detailed.md to a styled HTML file for headless PDF printing."""
import markdown
from pathlib import Path

SRC = Path(__file__).parent / "research_paper_detailed.md"
OUT = Path(__file__).parent / "research_paper_detailed.html"

CSS = """
@page { size: A4; margin: 2.2cm 2cm; }
body { font-family: Georgia, 'Times New Roman', serif; font-size: 11pt; line-height: 1.45; color: #111; max-width: 100%; margin: 0; }
h1 { font-size: 22pt; border-bottom: 3px solid #333; padding-bottom: 8px; }
h2 { font-size: 15pt; border-bottom: 1px solid #999; padding-bottom: 4px; margin-top: 1.6em; page-break-after: avoid; }
h3 { font-size: 12.5pt; margin-top: 1.4em; page-break-after: avoid; }
h4 { font-size: 11.5pt; }
p { text-align: justify; margin: 0.6em 0; }
code { font-family: Consolas, monospace; font-size: 9.5pt; background: #f2f2f2; padding: 1px 3px; }
pre { background: #f6f6f6; border: 1px solid #ddd; padding: 10px; font-size: 8.5pt; overflow-x: auto; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 1em 0; font-size: 9.5pt; page-break-inside: avoid; }
th, td { border: 1px solid #bbb; padding: 4px 7px; text-align: left; vertical-align: top; }
th { background: #ececec; }
hr { border: none; border-top: 1px solid #bbb; margin: 1.5em 0; }
ul, ol { margin: 0.5em 0 0.5em 1.5em; }
li { margin: 0.25em 0; }
blockquote { border-left: 3px solid #ccc; margin-left: 0; padding-left: 12px; color: #444; }
strong { color: #000; }
"""

text = SRC.read_text(encoding="utf-8")
html_body = markdown.markdown(
    text,
    extensions=["tables", "fenced_code", "toc", "sane_lists"],
)
html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>WTI-Brent Opening Arbitrage - Research Paper</title>
<style>{CSS}</style></head><body>{html_body}</body></html>"""
OUT.write_text(html, encoding="utf-8")
print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
