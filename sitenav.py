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

CSS = """<style id="sitenav-css">
.hr-nav,.hr-foot{--hn-bg:#fcfcfb;--hn-fg:#111;--hn-mu:#6b6963;--hn-bd:rgba(0,0,0,.1);--hn-on:#111;--hn-onfg:#fff;--hn-pos:#15803d;--hn-neg:#b91c1c;
  font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;color:var(--hn-fg)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .hr-nav,:root:not([data-theme="light"]) .hr-foot{
  --hn-bg:#141413;--hn-fg:#f2f2f0;--hn-mu:#9a988f;--hn-bd:rgba(255,255,255,.12);--hn-on:#f2f2f0;--hn-onfg:#111;--hn-pos:#4ade80;--hn-neg:#f87171}}
:root[data-theme="dark"] .hr-nav,:root[data-theme="dark"] .hr-foot{
  --hn-bg:#141413;--hn-fg:#f2f2f0;--hn-mu:#9a988f;--hn-bd:rgba(255,255,255,.12);--hn-on:#f2f2f0;--hn-onfg:#111;--hn-pos:#4ade80;--hn-neg:#f87171}
html{overflow-x:clip}
.hr-nav,.hr-foot{width:100vw;max-width:100vw;margin-left:calc(50% - 50vw);box-sizing:border-box}
.hr-nav{background:var(--hn-bg);border-bottom:1px solid var(--hn-bd);position:relative;z-index:40;margin-bottom:16px}
.hr-nav-in{max-width:1240px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:14px}
.hr-brand{font-weight:700;font-size:16px;color:var(--hn-fg)!important;text-decoration:none;white-space:nowrap;letter-spacing:-.01em}
.hr-links{display:flex;gap:2px;overflow-x:auto;scrollbar-width:none;flex:1 1 auto;min-width:0}
.hr-links::-webkit-scrollbar{display:none}
.hr-links a{padding:6px 10px;border-radius:999px;color:var(--hn-mu)!important;text-decoration:none!important;white-space:nowrap;font-weight:550;font-size:13.5px}
.hr-links a:hover{color:var(--hn-fg)!important;background:var(--hn-bd)}
.hr-links a[aria-current]{background:var(--hn-on);color:var(--hn-onfg)!important}
.hr-foot{border-top:1px solid var(--hn-bd);margin-top:40px;background:var(--hn-bg)}
.hr-foot p{max-width:1240px;margin:0 auto;padding:16px;color:var(--hn-mu);font-size:12.5px}
.hr-foot a{color:var(--hn-mu)!important}
@media (max-width:720px){.hr-nav-in{padding:8px 12px}}
</style>"""


def _record() -> dict | None:
    try:
        return json.loads(RECORD.read_text())
    except (OSError, ValueError):
        return None


def header(active: str = "", prefix: str = "") -> str:
    here = ' aria-current="page"' if active == "index" else ""
    return (f'{MARK}<nav class="hr-nav" aria-label="Site"><div class="hr-nav-in">'
            f'<a class="hr-brand" href="{prefix}index.html"><i class="hr-ball"></i>Hit Rates</a>'
            f'<div class="hr-links"><a href="{prefix}index.html"{here}>Today</a></div></div></nav>')


def footer(prefix: str = "") -> str:
    links = " · ".join(f'<a href="{prefix}{href}">{label}</a>' for label, href in FOOT_LINKS)
    return (FOOT_MARK + '<p>More: ' + links + '</p><p>Hit Rates is a stats project shared with mates, not betting advice. '
            f'Most lines on here lose money over time: the <a href="{prefix}papertrade.html">track record</a> '
            'shows it honestly. Prices change, so check before you bet. 18+, and if it stops being fun, '
            '<a href="https://www.begambleaware.org" rel="noopener">BeGambleAware.org</a>.</p></footer>')


def _head() -> str:
    try:
        return CSS + f'<style id="hr-theme">{THEME.read_text(encoding="utf-8")}</style>'
    except OSError:
        return CSS


def wrap(page: str, active: str = "", prefix: str = "", kind: str | None = None) -> str:
    """Add the shared header after <body ...> and the footer before </body>, once.
    kind names the page for the colour layer (html class hr-p-<kind>); it
    defaults to active, and match and pick pages pass "report" and "picker"."""
    if MARK in page or "<body" not in page:
        return page
    page = re.sub(r"<html(\s|>)", lambda m: f'<html class="hr-p-{kind or active or "page"}"{m.group(1)}', page, count=1)
    i = page.find("<body")
    j = page.find(">", i) + 1
    page = page[:j] + header(active, prefix) + page[j:]
    k = page.rfind("</body>")
    if k != -1:
        page = page[:k] + footer(prefix) + page[k:]
    h = page.find("</head>")
    if h != -1:
        page = page[:h] + _head() + page[h:]
    return page


def _cut(page: str, start: str, end: str, last: bool = False) -> str:
    """page without the stretch from start to end, both included."""
    i = page.rfind(start) if last else page.find(start)
    j = page.find(end, i) if i != -1 else -1
    return page if j == -1 else page[:i] + page[j + len(end):]


def refresh(page: str) -> str:
    """A page wrapped by an older version of this file, with today's header,
    footer and colours. The front page is left alone: it is rebuilt by every
    publish. Anything that does not look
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
