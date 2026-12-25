#!/usr/bin/env python3
"""Check a built site directory before deployment.

Usage: python3 scripts/site_check.py _site [--local _local]

Fails (exit 1) on: em or en dashes in rendered text, exclamation marks in prose, banned phrases, internal links or asset
references that do not resolve, images without alt text, a generator meta tag, leftover template placeholders, an
attribute given twice on one element (browsers drop the second, which once cost a chart its curves), a colour or a
drawing part that is used and defined nowhere, and a page that loads more than MAX_MB before anybody scrolls.

Prints as notes, without failing: sentences that announce something for a date that has passed. They depend on the day
and not on the change, so they must not stop a deployment.

Three private lists are read when they are there: banned-words.txt (a phrase per line, looked for in the text and in the
links), held-back.txt (a checksum, or a name with wildcards, of files that must not be published) and pictures.tsv (path,
checksum, origin, approval: a photograph that is new or changed fails until it is listed).
Only the standard library is used so the check runs anywhere.
"""
from __future__ import annotations

import calendar
import datetime as dt
import fnmatch
import hashlib
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

BANNED = [
    "world-leading", "cutting-edge", "pioneering", "groundbreaking", "state-of-the-art", "passionate",
    "seamless", "leverage", "unleash", "elevate", "top-tier", "lorem ipsum", "al-folio", "your name",
    "16% success", "MIST v1.2", "APOGEE-quality",
]
ROOT = Path(__file__).resolve().parent.parent
MAX_MB = 5
PHOTOS = "assets/img/photos/"
MONTHS = {m: i for i, m in enumerate(calendar.month_name) if m}
ANNOUNCED = re.compile(r"\b(will|planned|plans?|scheduled?|expected|expects|due|upcoming|forthcoming)\b", re.I)
A_DATE = re.compile(r"\b(?:(?:(\d{1,2}) )?(" + "|".join(MONTHS) + r") |(early|mid) )?(20\d\d)\b")
STAMP = re.compile(r"\b(?:As of|In) (" + "|".join(MONTHS) + r") (20\d\d)\b")
DASHES = re.compile("[–—]")


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.text: list[str] = []
        self.links: list[str] = []
        self.assets: list[str] = []
        self.images_without_alt = 0
        self.generator = False
        self.doubled: set[str] = set()
        self.ids: set[str] = set()
        self.parts: set[str] = set()
        self.used: set[str] = set()
        self.defined: set[str] = set()
        self.first: set[str] = set()
        self._skip = 0
        self._film = False
        self._opened = False

    def structure(self, tag, attrs):
        """What a drawing needs to show, and what the browser fetches before anybody scrolls."""
        names = [k for k, _ in attrs]
        self.doubled |= {f"{k} on <{tag}>" for k in names if names.count(k) > 1}
        a = dict(attrs)
        for k, v in attrs:
            v = v or ""
            self.parts |= set(re.findall(r"url\([\'\"]?#([\w-]+)", v))
            self.used |= set(re.findall(r"var\((--[\w-]+)\s*\)", v))
            self.defined |= set(re.findall(r"(--[\w-]+)\s*:", v))
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "use" and (a.get("href") or a.get("xlink:href") or "").startswith("#"):
            self.parts.add((a.get("href") or a.get("xlink:href"))[1:])
        if tag == "video":
            # a film marked data-loop loads as it nears the screen, so only the first of a page counts
            self._film = "autoplay" in a or ("data-loop" in a and not self._opened)
            self._opened = True
            self.first.add(a.get("poster") or "")
        if tag == "source" and self._film:
            self.first.add(a.get("src") or "")
            self._film = False  # a browser takes one of the sources
        if tag == "script" or (tag == "img" and a.get("loading") != "lazy"):
            self.first.add(a.get("src") or "")
        if tag == "link" and a.get("rel") in ("stylesheet", "preload"):
            self.first.add(a.get("href") or "")

    def handle_starttag(self, tag, attrs):
        self.structure(tag, attrs)
        a = dict(attrs)
        if tag in ("script", "style"):
            self._skip += 1
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag in ("img", "script", "source") and a.get("src"):
            self.assets.append(a["src"])
        if tag == "link" and a.get("href") and a.get("rel") in ("stylesheet", "icon", "preload"):
            self.assets.append(a["href"])
        if tag == "img" and not a.get("alt", "").strip() and a.get("role") != "presentation":
            self.images_without_alt += 1
        if tag == "meta" and a.get("name") == "generator":
            self.generator = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)


def local_target(site: Path, page: Path, ref: str) -> Path | None:
    parts = urlsplit(ref)
    if parts.scheme or parts.netloc or ref.startswith("mailto:") or ref.startswith("#"):
        return None
    path = unquote(parts.path)
    if not path:
        return None
    target = site / path.lstrip("/") if path.startswith("/") else page.parent / path
    if target.is_dir():
        target = target / "index.html"
    return target


def lines(path: Path) -> list[str]:
    """The entries of a private list, or none when the list is not on this machine."""
    if not path.exists():
        return []
    return [x.strip() for x in path.read_text().splitlines() if x.strip() and not x.startswith("#")]


def end_of(day: str, month: str, part: str, year: str) -> dt.date:
    """The last day that a date in the text can mean: a day, a month, the first quarter, the first half or a year."""
    m = MONTHS.get(month) or {"early": 3, "mid": 8}.get(part, 12)
    return dt.date(int(year), m, int(day) if day else calendar.monthrange(int(year), m)[1])


def passed(text: str, today: dt.date) -> list[str]:
    """Sentences that announce something for a date that is over, or that were stamped with a month two months ago."""
    out = []
    for sentence in re.split(r"(?<=[.?])\s+", re.sub(r"\s+", " ", text)):
        if not ANNOUNCED.search(sentence) or re.search(r"\b(was|were)\b", sentence):  # the past may name past dates
            continue
        stamp = STAMP.search(sentence)
        dates = [end_of(*d) for d in A_DATE.findall(STAMP.sub("", sentence))]
        old = stamp and end_of("", stamp[1], "", stamp[2]) + dt.timedelta(days=60) < today
        if old or (dates and max(dates) < today):
            out.append(sentence[-220:])
    return out


def private(site: Path, local: Path) -> tuple[list[str], list[str]]:
    """Files that must stay off the site, photographs that changed without a recorded approval, and those that wait."""
    found = []
    held = [x.split()[0] for x in lines(local / "held-back.txt")]
    listed = {c[0]: c for c in (x.split("\t") for x in lines(local / "pictures.tsv")) if len(c) > 3}
    for f in sorted(site.rglob("*")) if held or listed else []:
        name = str(f.relative_to(site))
        if not f.is_file() or name.endswith((".html", ".js", ".css", ".mp4")):
            continue
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        if digest in held or any(fnmatch.fnmatch(name, h) for h in held):
            found.append(f"{name}: held back, must not be published")
        if listed and (name.startswith(PHOTOS) or name in listed) and (name not in listed or listed[name][1] != digest):
            found.append(f"{name}: {'changed' if name in listed else 'new'} picture without a recorded origin and approval")
    waiting = [n for n, c in listed.items() if c[3].startswith("waiting") and (site / n).exists()]
    return found, [f"{len(waiting)} pictures are published and wait for approval: {', '.join(waiting)}"] if waiting else []


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    site = Path(argv[1]).resolve()
    local = Path(argv[argv.index("--local") + 1]) if "--local" in argv else ROOT / "_local"
    words = lines(local / "banned-words.txt")
    banned = BANNED + words
    styles = " ".join(p.read_text(errors="replace") for p in site.glob("assets/css/*.css"))
    scripts = " ".join(p.read_text(errors="replace") for p in site.glob("assets/js/*.js"))
    known = set(re.findall(r"(--[\w-]+)\s*:", styles)) | set(re.findall(r"setProperty\([\'\"](--[\w-]+)", scripts))
    findings, notes = private(site, local)
    for figure in sorted(ROOT.glob("_includes/figures/*.svg")):  # the build hides a doubled attribute, the source shows it
        drawing = Page()
        drawing.feed(figure.read_text(errors="replace"))
        findings += [f"{figure.name}: attribute given twice, {d}" for d in sorted(drawing.doubled)]
    for plain in sorted(site.glob("*.txt")):  # llms.txt says in words what the pages say
        findings += [f"{plain.name}: banned phrase {w!r}" for w in banned if w.lower() in plain.read_text(errors="replace").lower()]
    pages = list(site.rglob("*.html"))
    for page in pages:
        rel = page.relative_to(site)
        parser = Page()
        raw = page.read_text(errors="replace")
        parser.feed(raw)
        text = " ".join(parser.text)
        if DASHES.search(text):
            findings.append(f"{rel}: em or en dash in text")
        if "!" in re.sub(r"\s+", " ", text):
            findings.append(f"{rel}: exclamation mark in text")
        low = text.lower()
        for w in banned:
            if w.lower() in low:
                findings.append(f"{rel}: banned phrase {w!r}")
        for w in words:
            if any(w.lower() in ref.lower() for ref in parser.links):
                findings.append(f"{rel}: link to {w!r}")
        for d in sorted(parser.doubled):
            findings.append(f"{rel}: attribute given twice, {d}")
        own = parser.defined | {v for block in re.findall(r"<style[^>]*>(.*?)</style>", raw, re.S) for v in re.findall(r"(--[\w-]+)\s*:", block)}
        for v in sorted(parser.used - known - own):
            findings.append(f"{rel}: {v} is used and defined nowhere")
        for i in sorted(parser.parts - parser.ids):
            findings.append(f"{rel}: drawing part #{i} is missing")
        first = {local_target(site, page, ref) for ref in parser.first if ref}
        mb = (page.stat().st_size + sum(t.stat().st_size for t in first if t and t.is_file())) / 1e6
        if mb > MAX_MB:
            findings.append(f"{rel}: {mb:.1f} MB before anybody scrolls, more than {MAX_MB}")
        notes += [f"{rel}: the date has passed: {x}" for x in passed(text, dt.date.today())]
        if parser.generator:
            findings.append(f"{rel}: generator meta tag present")
        if parser.images_without_alt:
            findings.append(f"{rel}: {parser.images_without_alt} image(s) without alt text")
        if "{{" in text or "{%" in text:
            findings.append(f"{rel}: unrendered template syntax")
        for ref in parser.links + parser.assets:
            target = local_target(site, page, ref)
            if target is not None and not target.exists():
                findings.append(f"{rel}: broken local reference {ref}")
    for x in dict.fromkeys(notes):
        print("note:", x)
    for f in findings:
        print(f)
    print(f"{len(pages)} pages checked, {len(findings)} findings, {len(set(notes))} notes")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
