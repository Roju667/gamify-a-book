"""Turn a book's source files into plain text, one file per chapter, for writing questions.

    python tools/book_source.py extract SOURCE [SOURCE ...] --out .book-work/<book>
    python tools/book_source.py split .book-work/<book> --chapters .book-work/<book>/chapters.json

extract: SOURCE is a .pdf, .epub, .html/.htm, .txt/.md file or an http(s) URL to one of those.
Several sources (e.g. one PDF per chapter) are read in the order given. Writes:

    <out>/book.txt      all the text, with "=== <source> page N ===" markers for PDFs
    <out>/outline.txt   lines that look like headings, with their line numbers in book.txt

split: chapters.json lists the chapters to keep, in play order, each starting at a line of
book.txt: [{"number": 4, "title": "The Process", "start_line": 812}, ...]. A chapter ends where
the next one starts, or at its own "end_line" (use it to drop appendices or references).
Writes <out>/chapters/chNN.txt and prints each chapter's size.

Only the standard library is needed; PDFs need `pdftotext` (poppler-utils) or the pypdf package.
The work folder holds the book's text: keep it out of git (.book-work/ is ignored).
"""

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

HEADING = re.compile(
    r"^\s*(?:(?:chapter|part|appendix|section)\s+[\dIVXLC]+\b.*"  # Chapter 4 / Part II
    r"|\d{1,2}(?:\.\d{1,2}){0,2}\s+[A-Z][^.]{2,80})\s*$",         # 4 The Process / 4.2 Creation
    re.IGNORECASE,
)


class _Text(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "section", "article", "pre", "blockquote",
             "h1", "h2", "h3", "h4", "h5", "h6", "title"}
    SKIP = {"script", "style", "nav", "head"}

    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_to_text(markup: str) -> str:
    parser = _Text()
    parser.feed(markup)
    text = html.unescape("".join(parser.out))
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def pdf_pages(path: Path) -> list[str]:
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"],
                             check=True, capture_output=True).stdout.decode("utf-8", "replace")
        pages = out.split("\f")
        return pages[:-1] if pages and not pages[-1].strip() else pages
    try:
        from pypdf import PdfReader
    except ImportError:
        sys.exit("Reading PDFs needs `pdftotext` (poppler-utils) or `pip install pypdf`.")
    return [page.extract_text() or "" for page in PdfReader(str(path)).pages]


def epub_text(path: Path) -> str:
    """Chapters in spine (reading) order."""
    with zipfile.ZipFile(path) as z:
        container = z.read("META-INF/container.xml").decode("utf-8")
        opf_path = re.search(r'full-path="([^"]+)"', container).group(1)
        opf = z.read(opf_path).decode("utf-8")
        base = PurePosixPath(opf_path).parent
        items = {}
        for tag in re.findall(r"<item\b[^>]*>", opf):
            item_id = re.search(r'\bid="([^"]+)"', tag)
            href = re.search(r'\bhref="([^"]+)"', tag)
            if item_id and href:
                items[item_id.group(1)] = href.group(1)
        parts = []
        for idref in re.findall(r'<itemref\b[^>]*\bidref="([^"]+)"', opf):
            href = items.get(idref)
            if href:
                name = str(base / href) if str(base) != "." else href
                parts.append(html_to_text(z.read(name).decode("utf-8", "replace")))
        return "\n".join(parts)


def fetch(url: str, downloads: Path) -> Path:
    downloads.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "gamify-a-book/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read()
        kind = response.headers.get_content_type()
    name = Path(urllib.request.url2pathname(url.split("?")[0].rstrip("/").rsplit("/", 1)[-1])).name or "page"
    if not Path(name).suffix:
        name += {"application/pdf": ".pdf", "application/epub+zip": ".epub"}.get(kind, ".html")
    target = downloads / name
    target.write_bytes(body)
    return target


def source_text(source: str, downloads: Path) -> str:
    path = fetch(source, downloads) if re.match(r"https?://", source) else Path(source)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return "".join(f"\n=== {path.name} page {i} ===\n{page}"
                       for i, page in enumerate(pdf_pages(path), start=1))
    if suffix == ".epub":
        return epub_text(path)
    raw = path.read_text(encoding="utf-8", errors="replace")
    return html_to_text(raw) if suffix in (".html", ".htm", ".xhtml") else raw


def outline(lines: list[str]) -> list[tuple[int, str]]:
    return [(n, line.strip()) for n, line in enumerate(lines, start=1)
            if HEADING.match(line) and len(line.strip()) <= 90]


def extract(sources: list[str], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    text = "\n".join(f"\n=== source: {s} ===\n{source_text(s, out / 'downloads')}" for s in sources)
    (out / "book.txt").write_text(text, encoding="utf-8")
    lines = text.splitlines()
    heads = outline(lines)
    (out / "outline.txt").write_text("".join(f"{n:>7}  {h}\n" for n, h in heads), encoding="utf-8")
    print(f"book.txt: {len(lines)} lines, {len(text.split())} words from {len(sources)} source(s)")
    print(f"outline.txt: {len(heads)} heading-like lines")


def split(work: Path, chapters_file: Path) -> list[dict]:
    lines = (work / "book.txt").read_text(encoding="utf-8").splitlines()
    chapters = json.loads(chapters_file.read_text(encoding="utf-8"))
    starts = [c["start_line"] for c in chapters]
    if starts != sorted(starts) or len(set(starts)) != len(starts):
        sys.exit("chapters.json: start_line must increase from one chapter to the next")
    (work / "chapters").mkdir(exist_ok=True)
    report = []
    for i, ch in enumerate(chapters):
        end = ch.get("end_line") or (starts[i + 1] - 1 if i + 1 < len(chapters) else len(lines))
        body = "\n".join(lines[ch["start_line"] - 1:end])
        name = f"ch{int(ch['number']):02d}.txt"
        (work / "chapters" / name).write_text(f"# {ch['number']} {ch['title']}\n\n{body}\n", encoding="utf-8")
        report.append({"number": ch["number"], "title": ch["title"], "file": name,
                       "words": len(body.split())})
        print(f"Ch {ch['number']:>3} {ch['title']:<40} {len(body.split()):>7} words  chapters/{name}")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("sources", nargs="+")
    e.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("split")
    s.add_argument("work", type=Path)
    s.add_argument("--chapters", type=Path)
    args = parser.parse_args(argv)
    if args.cmd == "extract":
        extract(args.sources, args.out)
    else:
        split(args.work, args.chapters or args.work / "chapters.json")


if __name__ == "__main__":
    main()
