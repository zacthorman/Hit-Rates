"""One header and footer for every page (3 Nov 2026, redrawn 30 Dec 2026).

Every generator passes its finished HTML through wrap() before writing it, so
the site has one way around it. wrap() is idempotent, so pages that are
re-read and re-written keep a single header. The paper-trade record is not in
the header: it has its own page, linked from the footer.

    python sitenav.py refresh DIR

puts the current header, footer and colours on every page under DIR that
already has an older one. publish.sh runs it on the staged copy, because the
match pages are only rebuilt overnight and would otherwise lag the rest.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
THEME = ROOT / "sitenav.css"   # the colour layer, loaded after each page's own styles
RECORD = ROOT / "record.json"
MARK = "<!--sitenav-->"

FOOT_MARK = '<footer class="hr-foot">'

# Reference pages, linked from the footer only (3 Dec 2026 audit: none of them
# shows a strategy that holds up out of sample).
FOOT_LINKS = [
    ("Tonight", "tonight.html"),
    ("Track record", "papertrade.html"),
    ("Best bets", "best-bets-summary.html"),
    ("Paddy Power log", "pp-results.html"),
    ("Model v market", "market-check.html"),
]

# Barlow, kept in fonts/ (SIL Open Font Licence, fonts/OFL.txt) and published
# beside the pages, so nothing is requested from anyone else's server.
_RANGES = {
    "latin": "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD",
    "latin-ext": "U+0100-0130,U+0132-0151,U+0154-02BA,U+1E00-1E9F,U+1EF2-1EFF,U+20A0-20AB,U+20AD-20C0,U+2C60-2C7F,U+A720-A7FF",
}


def fonts(prefix: str = "") -> str:
    faces = "".join(
        f'@font-face{{font-family:"Barlow";font-weight:{weight};font-display:swap;'
        f'src:url("{prefix}fonts/barlow-{part}-{weight}-normal.woff2") format("woff2");unicode-range:{span}}}'
        for weight in (400, 600, 700) for part, span in _RANGES.items())
    return f'<style id="hr-fonts">{faces}</style>'


def _record() -> dict | None:
    try:
        return json.loads(RECORD.read_text())
    except (OSError, ValueError):
        return None


def header(active: str = "", prefix: str = "", slot: str = "") -> str:
    """slot is extra HTML for the bar (the sport tabs on the front page)."""
    here = ' aria-current="page"' if active == "index" else ""
    return (f'{MARK}<nav class="hr-nav" aria-label="Site"><div class="hr-nav-in">'
            f'<a class="hr-brand" href="{prefix}index.html"><i class="hr-ball"></i>Hit Rates</a>'
            f'<a class="hr-today" href="{prefix}index.html"{here}><i class="hr-ball live"></i>Today</a>'
            f'{slot}</div></nav><!--/sitenav-->')


def footer(prefix: str = "") -> str:
    links = "".join(f'<a href="{prefix}{href}">{label}</a>' for label, href in FOOT_LINKS)
    return (FOOT_MARK + f'<nav aria-label="More pages">{links}</nav>'
            '<p>Hit Rates is a stats project shared with mates, not betting advice. '
            f'Most lines on here lose money over time: the <a href="{prefix}papertrade.html">track record</a> '
            'shows it honestly. Prices change, so check before you bet. 18+, and if it stops being fun, '
            '<a href="https://www.begambleaware.org" rel="noopener">BeGambleAware.org</a>.</p></footer>')


def _head(prefix: str) -> str:
    try:
        theme = f'<style id="hr-theme">{THEME.read_text(encoding="utf-8")}</style>'
    except OSError:
        theme = ""
    return fonts(prefix) + theme


def wrap(page: str, active: str = "", prefix: str = "", kind: str | None = None, slot: str = "") -> str:
    """Add the shared header after <body ...> and the footer before </body>, once.
    kind names the page for the colour layer (html class hr-p-<kind>); it
    defaults to active, and match and pick pages pass "report" and "picker"."""
    if MARK in page or "<body" not in page:
        return page
    page = re.sub(r"<html(\s|>)", lambda m: f'<html class="hr-p-{kind or active or "page"}"{m.group(1)}', page, count=1)
    i = page.find("<body")
    j = page.find(">", i) + 1
    page = page[:j] + header(active, prefix, slot) + page[j:]
    k = page.rfind("</body>")
    if k != -1:
        page = page[:k] + footer(prefix) + page[k:]
    h = page.find("</head>")
    if h != -1:
        page = page[:h] + _head(prefix) + page[h:]
    return page


def _cut(page: str, start: str, end: str, last: bool = False) -> str:
    """page without the stretch from start to end, both included."""
    i = page.rfind(start) if last else page.find(start)
    j = page.find(end, i) if i != -1 else -1
    return page if j == -1 else page[:i] + page[j + len(end):]


def refresh(page: str) -> str:
    """A page wrapped by an older version of this file, with today's header,
    footer and colours. The front page is left alone: it is rebuilt by every
    publish and its header carries the sport tabs. Anything that does not look
    as expected is returned as it was."""
    at = page.find(MARK)
    if at == -1:
        return page
    kind = re.search(r'<html class="hr-p-([\w-]+)"', page[:at])
    prefix = re.search(r'class="hr-brand" href="([./]*)index\.html"', page[at:at + 4000])
    if not kind or not prefix or kind.group(1) == "index" or page.rfind(FOOT_MARK) == -1:
        return page
    active = "index" if re.search(r'index\.html" aria-current', page[at:at + 4000]) else ""
    out = page.replace(kind.group(0), "<html", 1)
    for name in ("sitenav-css", "hr-fonts", "hr-theme"):
        out = _cut(out, f'<style id="{name}">', "</style>")
    out = _cut(out, MARK, "</nav>").replace("<!--/sitenav-->", "", 1)
    out = _cut(out, FOOT_MARK, "</footer>", last=True)
    out = _cut(out, "<script>(function(){var a=document.querySelector('.hr-links", "</script>", last=True)
    return wrap(out, active, prefix.group(1), kind=kind.group(1))


def refresh_dir(folder: Path) -> int:
    done = 0
    for path in sorted(folder.rglob("*.html")):
        try:
            old = path.read_text(encoding="utf-8")
            new = refresh(old)
            if new != old:
                path.write_text(new, encoding="utf-8")
                done += 1
        except (OSError, ValueError) as exc:
            print(f"  {path.name}: header not refreshed ({type(exc).__name__}: {exc})")
    return done


def save_record(n: int, roi: float, bank: float, since: str = "") -> None:
    RECORD.write_text(json.dumps({"n": n, "roi": roi, "bank": bank, "since": since}) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "refresh":
        raise SystemExit("usage: python sitenav.py refresh DIR")
    print(f"  header refreshed on {refresh_dir(Path(sys.argv[2]))} page(s)")
