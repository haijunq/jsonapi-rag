# FortiManager JSON API RAG Builder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python crawler/parser that downloads FortiManager JSON API ReadTheDocs HTML pages and emits a RAG-ready JSON array at `dist/jsonapi-rag.json`.

**Architecture:** Implement one CLI script, `scripts/build_rag.py`, with `crawl`, `parse`, and `build` subcommands. Keep the implementation testable by separating URL filtering, local path mapping, HTML-to-text conversion, section extraction, record creation, and command orchestration into functions inside the script. Use tests with local HTML fixtures so parsing behavior is verifiable without network access.

**Tech Stack:** Python 3, standard library `argparse`, `json`, `pathlib`, `urllib`, `xml.etree.ElementTree`, plus installed `requests` and `beautifulsoup4`/`lxml` for HTTP and HTML parsing. Tests use Python standard library `unittest`.

## Global Constraints

- Target site is `https://how-to-fortimanager-api.readthedocs.io/en/latest/`.
- Raw HTML default directory is `source/raw_html`.
- Output JSON default path is `dist/jsonapi-rag.json`.
- Product version default is exactly `8.0.2`.
- Feature field is exactly `jsonapi_fortimanager`.
- Only HTML pages under `/en/latest/` may be crawled.
- Do not download images, CSS, JavaScript, PDFs, or other static assets.
- Do not follow external links.
- Do not use a large language model during crawling or parsing.
- Do not generate embeddings in this phase.
- Split on `h3` when a page contains `h3`; include `h4` and deeper content inside the parent `h3`.
- If no `h3` exists, fall back to `h2`, then `h1`, then whole main content.
- Every output record must have a hash-level `meta.reference_link`.
- Do not output `embed_titles`; output `meta.embed_title`.
- Clean numeric heading prefixes from `meta.title`, `meta.h1`, `meta.h2`, `meta.h3`, and `meta.embed_title`.
- Preserve code examples as fenced code blocks in `summary`.
- `meta.source_path` must be the repository-relative raw HTML path, for example `source/raw_html/index.html`, even when parsing from an absolute or temporary raw directory.
- Reference links for the documentation root must preserve the `/en/latest/` trailing slash before the hash, for example `https://how-to-fortimanager-api.readthedocs.io/en/latest/#overview`.

---

## File Structure

- Create `scripts/build_rag.py`
  - Owns CLI parsing, crawling, parsing, record generation, output writing, and verification-oriented status output.
- Create `tests/test_build_rag.py`
  - Unit tests for URL filtering, path mapping, heading cleanup, Markdown conversion, section splitting, record shape, and build helper behavior using local HTML snippets.
- Create `tests/fixtures/sample_page.html`
  - Sphinx-like page with `h1`, `h2`, `h3`, `h4`, paragraphs, lists, inline code, code block, table, and navigation-like elements.
- Create `tests/fixtures/no_h3_page.html`
  - Page that has `h1` and `h2` but no `h3`, proving fallback granularity.
- Modify `.gitignore`
  - Add generated directories `source/raw_html/` and `dist/` only if the generated artifacts should remain untracked. For this project, keep generated output untracked during script development but report produced files after verification.

## Task 1: CLI Skeleton and Pure URL Helpers

**Files:**
- Create: `scripts/build_rag.py`
- Create: `tests/test_build_rag.py`

**Interfaces:**
- Produces:
  - `DEFAULT_BASE_URL: str`
  - `STATIC_SUFFIXES: set[str]`
  - `normalize_page_url(url: str, base_url: str) -> str | None`
  - `is_static_asset(path: str) -> bool`
  - `url_to_raw_path(url: str, base_url: str, raw_dir: Path) -> Path`
  - `clean_heading(text: str) -> str`
  - `build_parser() -> argparse.ArgumentParser`
  - `main(argv: list[str] | None = None) -> int`
- Consumes: no project code.

- [ ] **Step 1: Write failing tests for URL helpers and CLI help**

Add this initial content to `tests/test_build_rag.py`:

```python
import argparse
import unittest
from pathlib import Path

from scripts.build_rag import (
    DEFAULT_BASE_URL,
    build_parser,
    clean_heading,
    is_static_asset,
    normalize_page_url,
    url_to_raw_path,
)


class UrlHelperTests(unittest.TestCase):
    def test_static_asset_detection(self):
        self.assertTrue(is_static_asset("/en/latest/_static/theme.css"))
        self.assertTrue(is_static_asset("/en/latest/image.PNG"))
        self.assertTrue(is_static_asset("/en/latest/manual.pdf"))
        self.assertFalse(is_static_asset("/en/latest/index.html"))
        self.assertFalse(is_static_asset("/en/latest/"))

    def test_normalize_page_url_accepts_only_latest_html_scope(self):
        self.assertEqual(
            normalize_page_url(
                "https://how-to-fortimanager-api.readthedocs.io/en/latest/index.html#intro",
                DEFAULT_BASE_URL,
            ),
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/index.html",
        )
        self.assertEqual(
            normalize_page_url("002_objects_management/002_objects_management.html#metadata", DEFAULT_BASE_URL),
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/002_objects_management/002_objects_management.html",
        )
        self.assertIsNone(normalize_page_url("https://example.com/en/latest/index.html", DEFAULT_BASE_URL))
        self.assertIsNone(normalize_page_url("https://how-to-fortimanager-api.readthedocs.io/en/stable/index.html", DEFAULT_BASE_URL))
        self.assertIsNone(normalize_page_url("https://how-to-fortimanager-api.readthedocs.io/en/latest/_static/theme.css", DEFAULT_BASE_URL))

    def test_url_to_raw_path_maps_index_and_nested_pages(self):
        self.assertEqual(
            url_to_raw_path(DEFAULT_BASE_URL, DEFAULT_BASE_URL, Path("source/raw_html")),
            Path("source/raw_html/index.html"),
        )
        self.assertEqual(
            url_to_raw_path(
                "https://how-to-fortimanager-api.readthedocs.io/en/latest/002_objects_management/002_objects_management.html",
                DEFAULT_BASE_URL,
                Path("source/raw_html"),
            ),
            Path("source/raw_html/002_objects_management/002_objects_management.html"),
        )

    def test_clean_heading_removes_numeric_prefix(self):
        self.assertEqual(clean_heading("3.1. Objects"), "Objects")
        self.assertEqual(clean_heading("3.1.1. How to add metadata"), "How to add metadata")
        self.assertEqual(clean_heading("Objects management"), "Objects management")


class CliTests(unittest.TestCase):
    def test_parser_accepts_required_commands(self):
        parser = build_parser()
        for command in ("crawl", "parse", "build"):
            args = parser.parse_args([command])
            self.assertEqual(args.command, command)
            self.assertEqual(args.product_version, "8.0.2")
            self.assertEqual(args.raw_dir, "source/raw_html")
            self.assertEqual(args.output, "dist/jsonapi-rag.json")

    def test_parser_rejects_unknown_command(self):
        parser = build_parser()
        with self.assertRaises(SystemExit):
            parser.parse_args(["unknown"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
python3 -m unittest tests.test_build_rag -v
```

Expected: FAIL with an import error because `scripts/build_rag.py` does not exist.

- [ ] **Step 3: Implement the minimal CLI and helper functions**

Create `scripts/build_rag.py` with:

```python
#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse


DEFAULT_BASE_URL = "https://how-to-fortimanager-api.readthedocs.io/en/latest/"
DEFAULT_RAW_DIR = "source/raw_html"
DEFAULT_OUTPUT = "dist/jsonapi-rag.json"
DEFAULT_PRODUCT_VERSION = "8.0.2"

STATIC_SUFFIXES = {
    ".css",
    ".js",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".pdf",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
}


def is_static_asset(path: str) -> bool:
    return Path(urlparse(path).path).suffix.lower() in STATIC_SUFFIXES


def normalize_page_url(url: str, base_url: str) -> str | None:
    joined = urljoin(base_url, url)
    defragged, _fragment = urldefrag(joined)
    parsed = urlparse(defragged)
    base = urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        return None
    if parsed.netloc != base.netloc:
        return None
    if not parsed.path.startswith(base.path):
        return None
    if is_static_asset(parsed.path):
        return None
    suffix = Path(parsed.path).suffix.lower()
    if suffix and suffix not in {".html", ".htm"}:
        return None
    if parsed.path.endswith("/"):
        return defragged
    return defragged


def url_to_raw_path(url: str, base_url: str, raw_dir: Path) -> Path:
    parsed = urlparse(url)
    base = urlparse(base_url)
    relative = parsed.path.removeprefix(base.path).lstrip("/")
    if not relative:
        relative = "index.html"
    if relative.endswith("/"):
        relative += "index.html"
    return raw_dir / relative


def clean_heading(text: str) -> str:
    compact = " ".join(text.split())
    return re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", compact).strip()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build a FortiManager JSON API RAG dataset.")
    parser.add_argument("command", choices=("crawl", "parse", "build"))
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--raw-dir", default=DEFAULT_RAW_DIR)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--product-version", default=DEFAULT_PRODUCT_VERSION)
    parser.add_argument("--delay", type=float, default=0.2)
    parser.add_argument("--timeout", type=float, default=20)
    parser.add_argument("--force", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "crawl":
        print("crawl is not implemented yet")
        return 0
    if args.command == "parse":
        print("parse is not implemented yet")
        return 0
    if args.command == "build":
        print("build is not implemented yet")
        return 0
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
```

Create an empty `scripts/__init__.py` if imports require it on the local Python version:

```python
```

- [ ] **Step 4: Run tests to verify they pass**

Run:

```bash
python3 -m unittest tests.test_build_rag -v
python3 scripts/build_rag.py --help
```

Expected: unittest PASS; help output lists `crawl`, `parse`, `build`, `--raw-dir`, `--output`, and `--product-version`.

- [ ] **Step 5: Commit Task 1**

```bash
git add scripts tests
git commit -m "feat: add rag builder cli skeleton"
```

## Task 2: HTML Crawling and Page Discovery

**Files:**
- Modify: `scripts/build_rag.py`
- Modify: `tests/test_build_rag.py`

**Interfaces:**
- Consumes:
  - `normalize_page_url(url: str, base_url: str) -> str | None`
  - `url_to_raw_path(url: str, base_url: str, raw_dir: Path) -> Path`
- Produces:
  - `extract_page_links(html: str, current_url: str, base_url: str) -> set[str]`
  - `parse_sitemap_urls(xml_text: str, base_url: str) -> set[str]`
  - `fetch_html(session: requests.Session, url: str, timeout: float) -> str | None`
  - `crawl_pages(base_url: str, raw_dir: Path, force: bool, delay: float, timeout: float) -> dict[str, object]`

- [ ] **Step 1: Add failing tests for link and sitemap discovery**

Append to `tests/test_build_rag.py`:

```python
from scripts.build_rag import extract_page_links, parse_sitemap_urls


class DiscoveryTests(unittest.TestCase):
    def test_extract_page_links_keeps_only_valid_html_pages(self):
        html = """
        <html><body>
          <a href="index.html#top">Index</a>
          <a href="002_objects_management/002_objects_management.html#metadata">Metadata</a>
          <a href="_static/theme.css">CSS</a>
          <a href="https://example.com/outside.html">External</a>
          <a href="../stable/index.html">Stable</a>
        </body></html>
        """
        links = extract_page_links(html, DEFAULT_BASE_URL, DEFAULT_BASE_URL)
        self.assertEqual(
            links,
            {
                "https://how-to-fortimanager-api.readthedocs.io/en/latest/index.html",
                "https://how-to-fortimanager-api.readthedocs.io/en/latest/002_objects_management/002_objects_management.html",
            },
        )

    def test_parse_sitemap_urls_filters_to_latest_html(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>https://how-to-fortimanager-api.readthedocs.io/en/latest/index.html</loc></url>
          <url><loc>https://how-to-fortimanager-api.readthedocs.io/en/latest/intro.html#x</loc></url>
          <url><loc>https://how-to-fortimanager-api.readthedocs.io/en/stable/index.html</loc></url>
          <url><loc>https://example.com/outside.html</loc></url>
        </urlset>
        """
        self.assertEqual(
            parse_sitemap_urls(xml, DEFAULT_BASE_URL),
            {
                "https://how-to-fortimanager-api.readthedocs.io/en/latest/index.html",
                "https://how-to-fortimanager-api.readthedocs.io/en/latest/intro.html",
            },
        )
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
python3 -m unittest tests.test_build_rag.DiscoveryTests -v
```

Expected: FAIL because `extract_page_links` and `parse_sitemap_urls` are missing.

- [ ] **Step 3: Implement discovery and crawler functions**

Add imports to `scripts/build_rag.py`:

```python
import time
import xml.etree.ElementTree as ET
from collections import deque
from bs4 import BeautifulSoup
import requests
```

Add functions:

```python
def extract_page_links(html: str, current_url: str, base_url: str) -> set[str]:
    soup = BeautifulSoup(html, "lxml")
    links: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        normalized = normalize_page_url(urljoin(current_url, anchor["href"]), base_url)
        if normalized:
            links.add(normalized)
    return links


def parse_sitemap_urls(xml_text: str, base_url: str) -> set[str]:
    urls: set[str] = set()
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return urls
    for loc in root.findall(".//{*}loc"):
        if loc.text:
            normalized = normalize_page_url(loc.text.strip(), base_url)
            if normalized:
                urls.add(normalized)
    return urls


def fetch_html(session: requests.Session, url: str, timeout: float) -> str | None:
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    content_type = response.headers.get("content-type", "")
    if "text/html" not in content_type.lower() and not urlparse(url).path.endswith((".html", "/")):
        return None
    return response.text


def discover_sitemap(session: requests.Session, base_url: str, timeout: float) -> set[str]:
    sitemap_url = urljoin(base_url, "/sitemap.xml")
    try:
        response = session.get(sitemap_url, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException:
        return set()
    return parse_sitemap_urls(response.text, base_url)


def crawl_pages(base_url: str, raw_dir: Path, force: bool, delay: float, timeout: float) -> dict[str, object]:
    session = requests.Session()
    queue = deque(sorted(discover_sitemap(session, base_url, timeout) or {base_url}))
    seen: set[str] = set()
    failed: list[str] = []
    downloaded = 0
    skipped = 0

    while queue:
        url = queue.popleft()
        normalized = normalize_page_url(url, base_url)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        target = url_to_raw_path(normalized, base_url, raw_dir)
        if target.exists() and not force:
            skipped += 1
            try:
                html = target.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                html = ""
            for link in extract_page_links(html, normalized, base_url):
                if link not in seen:
                    queue.append(link)
            continue
        try:
            html = fetch_html(session, normalized, timeout)
        except requests.RequestException:
            failed.append(normalized)
            continue
        if not html:
            skipped += 1
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
        downloaded += 1
        for link in extract_page_links(html, normalized, base_url):
            if link not in seen:
                queue.append(link)
        if delay:
            time.sleep(delay)

    result = {"seen": len(seen), "downloaded": downloaded, "skipped": skipped, "failed": failed}
    print(f"crawl complete: seen={len(seen)} downloaded={downloaded} skipped={skipped} failed={len(failed)}")
    if failed:
        print("failed pages:")
        for url in failed:
            print(f"- {url}")
    return result
```

Update `main()` crawl branch:

```python
    if args.command == "crawl":
        crawl_pages(args.base_url, Path(args.raw_dir), args.force, args.delay, args.timeout)
        return 0
```

- [ ] **Step 4: Run tests and a non-network help check**

Run:

```bash
python3 -m unittest tests.test_build_rag -v
python3 scripts/build_rag.py --help
```

Expected: PASS and help check succeeds.

- [ ] **Step 5: Commit Task 2**

```bash
git add scripts/build_rag.py tests/test_build_rag.py
git commit -m "feat: add html page discovery"
```

## Task 3: HTML-to-Markdown Conversion

**Files:**
- Create: `tests/fixtures/sample_page.html`
- Modify: `scripts/build_rag.py`
- Modify: `tests/test_build_rag.py`

**Interfaces:**
- Produces:
  - `extract_main_content(soup: BeautifulSoup) -> Tag | BeautifulSoup`
  - `node_to_markdown(node: object) -> str`
  - `children_to_markdown(nodes: list[object]) -> str`

- [ ] **Step 1: Add fixture with code, list, and table**

Create `tests/fixtures/sample_page.html`:

```html
<!doctype html>
<html>
<head><title>Objects management - FortiManager API</title></head>
<body>
  <nav>Navigation should not appear</nav>
  <div role="main" class="document">
    <section id="objects-management">
      <h1>3. Objects management</h1>
      <section id="objects">
        <h2>3.1. Objects</h2>
        <section id="metadata">
          <h3>3.1.1. How to add metadata</h3>
          <p>Use <code>set</code> to add metadata.</p>
          <ul>
            <li>Open an object database.</li>
            <li>Send a JSON RPC request.</li>
          </ul>
          <pre>{
  "method": "set",
  "params": [
    {"url": "/pm/config/adom/root/obj/firewall/address"}
  ]
}</pre>
          <h4>Request fields</h4>
          <table>
            <tr><th>Name</th><th>Description</th></tr>
            <tr><td>method</td><td>JSON RPC method</td></tr>
          </table>
        </section>
      </section>
    </section>
  </div>
  <footer>Footer should not appear</footer>
</body>
</html>
```

- [ ] **Step 2: Add failing Markdown conversion tests**

Append to `tests/test_build_rag.py`:

```python
from bs4 import BeautifulSoup
from scripts.build_rag import children_to_markdown, extract_main_content


class MarkdownConversionTests(unittest.TestCase):
    def test_main_content_excludes_navigation_shell(self):
        html = Path("tests/fixtures/sample_page.html").read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "lxml")
        main = extract_main_content(soup)
        text = main.get_text(" ", strip=True)
        self.assertIn("How to add metadata", text)
        self.assertNotIn("Navigation should not appear", text)
        self.assertNotIn("Footer should not appear", text)

    def test_children_to_markdown_preserves_code_and_table(self):
        html = Path("tests/fixtures/sample_page.html").read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "lxml")
        h3 = soup.find("h3")
        nodes = []
        for sibling in h3.next_siblings:
            if getattr(sibling, "name", None) == "h3":
                break
            nodes.append(sibling)
        markdown = children_to_markdown(nodes)
        self.assertIn("Use `set` to add metadata.", markdown)
        self.assertIn("- Open an object database.", markdown)
        self.assertIn("```", markdown)
        self.assertIn('"method": "set"', markdown)
        self.assertIn("| Name | Description |", markdown)
        self.assertIn("#### Request fields", markdown)
```

- [ ] **Step 3: Run tests to verify they fail**

Run:

```bash
python3 -m unittest tests.test_build_rag.MarkdownConversionTests -v
```

Expected: FAIL because Markdown functions are missing.

- [ ] **Step 4: Implement main extraction and Markdown conversion**

Add imports:

```python
from bs4 import BeautifulSoup, NavigableString, Tag
```

Add functions:

```python
def extract_main_content(soup: BeautifulSoup) -> Tag | BeautifulSoup:
    for selector in (
        "main",
        "article",
        "div[role='main']",
        "div.document",
        "div.body",
        "section",
    ):
        found = soup.select_one(selector)
        if found:
            for remove in found.select("script, style, nav, footer, aside, form, .wy-breadcrumbs, .rst-footer-buttons"):
                remove.decompose()
            return found
    for remove in soup.select("script, style, nav, footer, aside, form"):
        remove.decompose()
    return soup


def inline_text(node: object) -> str:
    if isinstance(node, NavigableString):
        return str(node)
    if not isinstance(node, Tag):
        return ""
    if node.name == "code":
        return f"`{node.get_text('', strip=False).strip()}`"
    return "".join(inline_text(child) for child in node.children)


def normalize_text(text: str) -> str:
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


def table_to_markdown(table: Tag) -> str:
    rows: list[list[str]] = []
    for tr in table.find_all("tr"):
        cells = [normalize_text(cell.get_text(" ", strip=True)) for cell in tr.find_all(["th", "td"])]
        if cells:
            rows.append(cells)
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    padded = [row + [""] * (width - len(row)) for row in rows]
    header = padded[0]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * width) + " |",
    ]
    for row in padded[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def node_to_markdown(node: object) -> str:
    if isinstance(node, NavigableString):
        return normalize_text(str(node))
    if not isinstance(node, Tag):
        return ""
    name = node.name or ""
    if name in {"script", "style", "nav", "footer", "aside", "form"}:
        return ""
    if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        level = int(name[1])
        return f"{'#' * level} {clean_heading(node.get_text(' ', strip=True))}"
    if name == "p":
        return normalize_text(inline_text(node))
    if name in {"pre"}:
        code = node.get_text("\n", strip=False).strip("\n")
        return f"```json\n{code}\n```"
    if name == "blockquote":
        body = children_to_markdown(list(node.children))
        return "\n".join(f"> {line}" if line else ">" for line in body.splitlines())
    if name in {"ul", "ol"}:
        ordered = name == "ol"
        lines: list[str] = []
        for index, li in enumerate(node.find_all("li", recursive=False), start=1):
            marker = f"{index}." if ordered else "-"
            lines.append(f"{marker} {normalize_text(inline_text(li))}")
        return "\n".join(lines)
    if name == "table":
        return table_to_markdown(node)
    return children_to_markdown(list(node.children))


def children_to_markdown(nodes: list[object]) -> str:
    blocks: list[str] = []
    for node in nodes:
        block = node_to_markdown(node).strip()
        if block:
            blocks.append(block)
    return "\n\n".join(blocks)
```

- [ ] **Step 5: Run tests to verify they pass**

Run:

```bash
python3 -m unittest tests.test_build_rag -v
```

Expected: PASS.

- [ ] **Step 6: Commit Task 3**

```bash
git add scripts/build_rag.py tests/test_build_rag.py tests/fixtures/sample_page.html
git commit -m "feat: convert documentation html to markdown"
```

## Task 4: Section Extraction and RAG Record Generation

**Files:**
- Create: `tests/fixtures/no_h3_page.html`
- Modify: `scripts/build_rag.py`
- Modify: `tests/test_build_rag.py`

**Interfaces:**
- Consumes:
  - `extract_main_content(soup: BeautifulSoup) -> Tag | BeautifulSoup`
  - `children_to_markdown(nodes: list[object]) -> str`
  - `clean_heading(text: str) -> str`
- Produces:
  - `stable_slug(text: str) -> str`
  - `heading_anchor(heading: Tag) -> tuple[str, bool]`
  - `extract_sections(html: str, page_url: str, source_path: Path, product_version: str) -> list[dict[str, object]]`
  - `parse_raw_html(raw_dir: Path, output: Path, base_url: str, product_version: str) -> list[dict[str, object]]`

- [ ] **Step 1: Add no-`h3` fixture**

Create `tests/fixtures/no_h3_page.html`:

```html
<!doctype html>
<html>
<head><title>Introduction - FortiManager API</title></head>
<body>
  <div role="main" class="document">
    <section id="intro">
      <h1>1. Introduction</h1>
      <section id="overview">
        <h2>1.1. Overview</h2>
        <p>FortiManager JSON API overview.</p>
      </section>
    </section>
  </div>
</body>
</html>
```

- [ ] **Step 2: Add failing section extraction tests**

Append to `tests/test_build_rag.py`:

```python
from scripts.build_rag import extract_sections, parse_raw_html


class SectionExtractionTests(unittest.TestCase):
    def test_extract_sections_splits_on_h3_and_keeps_h4_inside_summary(self):
        html = Path("tests/fixtures/sample_page.html").read_text(encoding="utf-8")
        records = extract_sections(
            html,
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/002_objects_management/002_objects_management.html",
            Path("source/raw_html/002_objects_management/002_objects_management.html"),
            "8.0.2",
        )
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["feature"], "jsonapi_fortimanager")
        self.assertEqual(record["product_version"], "8.0.2")
        self.assertEqual(record["meta"]["section_level"], 3)
        self.assertEqual(record["meta"]["title"], "How to add metadata")
        self.assertEqual(record["meta"]["h1"], "Objects management")
        self.assertEqual(record["meta"]["h2"], "Objects")
        self.assertEqual(record["meta"]["h3"], "How to add metadata")
        self.assertEqual(record["meta"]["embed_title"], "How to add metadata. Context: Objects, Objects management.")
        self.assertEqual(
            record["meta"]["reference_link"],
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/002_objects_management/002_objects_management.html#metadata",
        )
        self.assertIn("#### Request fields", record["summary"])
        self.assertIn("```json", record["summary"])

    def test_extract_sections_falls_back_to_h2_when_no_h3_exists(self):
        html = Path("tests/fixtures/no_h3_page.html").read_text(encoding="utf-8")
        records = extract_sections(
            html,
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/index.html",
            Path("source/raw_html/index.html"),
            "8.0.2",
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["meta"]["section_level"], 2)
        self.assertEqual(records[0]["meta"]["title"], "Overview")
        self.assertEqual(records[0]["meta"]["h1"], "Introduction")
        self.assertEqual(records[0]["meta"]["h2"], "Overview")
        self.assertIn("# Overview", records[0]["summary"])
```

- [ ] **Step 3: Run tests to verify they fail**

Run:

```bash
python3 -m unittest tests.test_build_rag.SectionExtractionTests -v
```

Expected: FAIL because section extraction functions are missing.

- [ ] **Step 4: Implement section extraction and JSON writing**

Add functions:

```python
def stable_slug(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", clean_heading(text).lower()).strip("-")
    return slug or "section"


def heading_anchor(heading: Tag) -> tuple[str, bool]:
    if heading.get("id"):
        return str(heading["id"]), False
    parent = heading.parent if isinstance(heading.parent, Tag) else None
    if parent and parent.get("id"):
        return str(parent["id"]), False
    anchor = heading.find("a", class_=re.compile("headerlink|anchor"))
    if anchor and anchor.get("href", "").startswith("#"):
        return anchor["href"][1:], False
    return stable_slug(heading.get_text(" ", strip=True)), True


def ancestor_headings(heading: Tag) -> dict[int, str]:
    context: dict[int, str] = {}
    current = heading
    while current:
        previous = current.find_previous(["h1", "h2", "h3"])
        if not previous:
            break
        level = int(previous.name[1])
        current_level = int(heading.name[1])
        if level < current_level and level not in context:
            context[level] = clean_heading(previous.get_text(" ", strip=True))
        current = previous
    return context


def page_title_from_soup(soup: BeautifulSoup, h1: str | None) -> str:
    if h1:
        return h1
    if soup.title:
        return clean_heading(soup.title.get_text(" ", strip=True).split(" - ")[0])
    return "Untitled"


def nodes_until_next_heading(heading: Tag, split_level: int) -> list[object]:
    nodes: list[object] = []
    for sibling in heading.next_siblings:
        name = getattr(sibling, "name", None)
        if name in {"h1", "h2", "h3"} and int(name[1]) <= split_level:
            break
        nodes.append(sibling)
    return nodes


def build_embed_title(title: str, context_values: list[str]) -> str:
    deduped: list[str] = []
    for value in context_values:
        if value and value != title and value not in deduped:
            deduped.append(value)
    if not deduped:
        return f"{title}."
    return f"{title}. Context: {', '.join(deduped)}."


def source_path_to_page_url(source_path: Path, raw_dir: Path, base_url: str) -> str:
    relative = source_path.relative_to(raw_dir).as_posix()
    if relative == "index.html":
        return base_url
    return urljoin(base_url, relative)


def extract_sections(html: str, page_url: str, source_path: Path, product_version: str) -> list[dict[str, object]]:
    soup = BeautifulSoup(html, "lxml")
    main = extract_main_content(soup)
    headings = list(main.find_all(["h1", "h2", "h3"]))
    split_level = 0
    for candidate in (3, 2, 1):
        if any(heading.name == f"h{candidate}" for heading in headings):
            split_level = candidate
            break
    if not split_level:
        markdown = children_to_markdown(list(main.children))
        if not markdown.strip():
            return []
        title = page_title_from_soup(soup, None)
        anchor = stable_slug(title)
        return [{
            "title": f"{urlparse(page_url).path.removeprefix('/en/latest/').lstrip('/') or 'index.html'}#{anchor}",
            "summary": f"# {title}\n\n{markdown}".strip(),
            "feature": "jsonapi_fortimanager",
            "product_version": product_version,
            "meta": {
                "reference_link": f"{page_url.rstrip('/')}#{anchor}",
                "title": title,
                "page_title": title,
                "section_level": 1,
                "embed_title": f"{title}.",
                "source_path": source_path.as_posix(),
                "generated_anchor": True,
            },
        }]

    records: list[dict[str, object]] = []
    split_headings = [heading for heading in headings if heading.name == f"h{split_level}"]
    for heading in split_headings:
        title = clean_heading(heading.get_text(" ", strip=True))
        anchor, generated = heading_anchor(heading)
        context = ancestor_headings(heading)
        h1 = context.get(1) if split_level > 1 else title
        h2 = context.get(2) if split_level > 2 else (title if split_level == 2 else None)
        h3 = title if split_level == 3 else None
        page_title = page_title_from_soup(soup, h1)
        context_values = [value for value in (h2, h1) if value]
        body = children_to_markdown(nodes_until_next_heading(heading, split_level))
        heading_prefix = "#" * split_level
        summary = f"{heading_prefix} {title}"
        if body:
            summary += f"\n\n{body}"
        path_part = urlparse(page_url).path.removeprefix("/en/latest/").lstrip("/") or "index.html"
        meta = {
            "reference_link": f"{page_url.rstrip('/')}#{anchor}",
            "title": title,
            "page_title": page_title,
            "section_level": split_level,
            "embed_title": build_embed_title(title, context_values),
            "source_path": source_path.as_posix(),
        }
        if h1:
            meta["h1"] = h1
        if h2:
            meta["h2"] = h2
        if h3:
            meta["h3"] = h3
        if generated:
            meta["generated_anchor"] = True
        records.append({
            "title": f"{path_part}#{anchor}",
            "summary": summary,
            "feature": "jsonapi_fortimanager",
            "product_version": product_version,
            "meta": meta,
        })
    return records


def parse_raw_html(raw_dir: Path, output: Path, base_url: str, product_version: str) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for path in sorted(raw_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {"", ".html", ".htm"}:
            continue
        html = path.read_text(encoding="utf-8", errors="ignore")
        page_url = source_path_to_page_url(path, raw_dir, base_url)
        records.extend(extract_sections(html, page_url, path, product_version))
    if not records:
        raise RuntimeError(f"no RAG records produced from {raw_dir}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"parse complete: records={len(records)} output={output}")
    return records
```

Add missing import:

```python
import json
```

Update `main()` parse and build branches:

```python
    if args.command == "parse":
        parse_raw_html(Path(args.raw_dir), Path(args.output), args.base_url, args.product_version)
        return 0
    if args.command == "build":
        crawl_pages(args.base_url, Path(args.raw_dir), args.force, args.delay, args.timeout)
        parse_raw_html(Path(args.raw_dir), Path(args.output), args.base_url, args.product_version)
        return 0
```

- [ ] **Step 5: Run tests to verify they pass**

Run:

```bash
python3 -m unittest tests.test_build_rag -v
```

Expected: PASS.

- [ ] **Step 6: Commit Task 4**

```bash
git add scripts/build_rag.py tests/test_build_rag.py tests/fixtures/no_h3_page.html
git commit -m "feat: generate rag records from html sections"
```

## Task 5: Verification Commands and End-to-End Acceptance

**Files:**
- Modify: `.gitignore`
- Modify: `scripts/build_rag.py`
- Modify: `tests/test_build_rag.py`

**Interfaces:**
- Consumes all previous functions.
- Produces final verified CLI behavior and generated runtime artifacts:
  - `source/raw_html/`
  - `dist/jsonapi-rag.json`

- [ ] **Step 1: Add generated outputs to `.gitignore`**

Modify `.gitignore` to:

```gitignore
.DS_Store
source/raw_html/
dist/
```

- [ ] **Step 2: Add integration test for parse output file**

Append to `tests/test_build_rag.py`:

```python
import json
import tempfile


class ParseRawHtmlIntegrationTests(unittest.TestCase):
    def test_parse_raw_html_writes_json_array_with_required_invariants(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_dir = root / "source" / "raw_html"
            output = root / "dist" / "jsonapi-rag.json"
            nested = raw_dir / "002_objects_management"
            nested.mkdir(parents=True)
            (nested / "002_objects_management.html").write_text(
                Path("tests/fixtures/sample_page.html").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            records = parse_raw_html(raw_dir, output, DEFAULT_BASE_URL, "8.0.2")
            self.assertEqual(len(records), 1)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertIsInstance(data, list)
            item = data[0]
            self.assertIn("#metadata", item["meta"]["reference_link"])
            self.assertEqual(item["feature"], "jsonapi_fortimanager")
            self.assertEqual(item["product_version"], "8.0.2")
            self.assertNotRegex(item["meta"]["embed_title"], r"^\s*\d+(?:\.\d+)*")
            self.assertIn("```json", item["summary"])
```

- [ ] **Step 3: Run all local tests**

Run:

```bash
python3 -m unittest tests.test_build_rag -v
```

Expected: PASS.

- [ ] **Step 4: Run static help check**

Run:

```bash
python3 scripts/build_rag.py --help
```

Expected:

- Exit status 0.
- Output includes `crawl`, `parse`, `build`, `--raw-dir`, `--output`, and `--product-version`.

- [ ] **Step 5: Run crawl verification against the live site**

Run:

```bash
python3 scripts/build_rag.py crawl --force
```

Expected:

- Exit status 0.
- `source/raw_html/` exists.
- At least one HTML page is saved.
- Status line reports at least one downloaded or existing HTML page.

Then run:

```bash
find source/raw_html -type f | head
find source/raw_html -type f \( -name '*.css' -o -name '*.js' -o -name '*.png' -o -name '*.jpg' -o -name '*.gif' -o -name '*.svg' -o -name '*.pdf' \)
```

Expected:

- First command lists HTML files.
- Second command prints nothing.

Then run:

```bash
python3 -c 'from pathlib import Path
files=list(Path("source/raw_html").rglob("*"))
bad=[p for p in files if p.is_file() and p.suffix.lower() in {".css",".js",".png",".jpg",".jpeg",".gif",".svg",".pdf"}]
html=[p for p in files if p.is_file() and p.suffix.lower() in {"",".html"}]
assert html, "no html files found"
assert not bad, f"static assets were downloaded: {bad[:5]}"
for p in html[:20]:
    text=p.read_text(encoding="utf-8", errors="ignore").lower()
    assert "<html" in text or "<!doctype html" in text, f"not html-like: {p}"
print(f"crawl invariant ok: {len(html)} html-like files, {len(bad)} static assets")'
```

Expected: Prints `crawl invariant ok: ...`.

- [ ] **Step 6: Run parse verification**

Run:

```bash
python3 scripts/build_rag.py parse
python3 -m json.tool dist/jsonapi-rag.json >/tmp/jsonapi-rag.validated.json
```

Expected:

- Exit status 0 for both commands.
- `dist/jsonapi-rag.json` is valid JSON.

Then run:

```bash
python3 -c 'import json, re
from pathlib import Path
data=json.loads(Path("dist/jsonapi-rag.json").read_text(encoding="utf-8"))
assert isinstance(data, list), "output is not a JSON array"
assert data, "output array is empty"
required={"title","summary","feature","product_version","meta"}
meta_required={"reference_link","title","page_title","section_level","embed_title","source_path"}
for i,item in enumerate(data):
    missing=required-set(item)
    assert not missing, f"record {i} missing top-level fields: {missing}"
    assert item["feature"]=="jsonapi_fortimanager", f"record {i} feature mismatch"
    assert item["product_version"]=="8.0.2", f"record {i} product_version mismatch"
    assert item["summary"].strip(), f"record {i} empty summary"
    meta=item["meta"]
    missing_meta=meta_required-set(meta)
    assert not missing_meta, f"record {i} missing meta fields: {missing_meta}"
    link=meta["reference_link"]
    assert link.startswith("https://how-to-fortimanager-api.readthedocs.io/en/latest/"), f"record {i} bad reference_link host: {link}"
    assert "#" in link and not link.endswith("#"), f"record {i} reference_link has no concrete hash: {link}"
    assert meta["source_path"].startswith("source/raw_html/"), f"record {i} bad source_path"
    assert not re.match(r"^\s*\d+(?:\.\d+)*\.?\s+", meta["embed_title"]), f"record {i} embed_title starts with numbering"
    assert meta["title"] in meta["embed_title"], f"record {i} embed_title does not include section title"
print(f"parse invariant ok: {len(data)} records")'
```

Expected: Prints `parse invariant ok: ...`.

- [ ] **Step 7: Run code-block and granularity verification**

Run:

```bash
grep -n '```' dist/jsonapi-rag.json | head
```

Expected: Prints at least one fenced code block marker.

Run:

```bash
python3 -c 'import json
from pathlib import Path
data=json.loads(Path("dist/jsonapi-rag.json").read_text(encoding="utf-8"))
with_blocks=[item for item in data if "```" in item["summary"]]
assert with_blocks, "no fenced code blocks found in summaries"
assert any("\n" in item["summary"].split("```", 2)[1] for item in with_blocks if item["summary"].count("```") >= 2), "fenced code blocks do not appear to preserve line breaks"
print(f"code block invariant ok: {len(with_blocks)} records contain fenced code blocks")'
```

Expected: Prints `code block invariant ok: ...`.

Run:

```bash
python3 -c 'import json
from pathlib import Path
data=json.loads(Path("dist/jsonapi-rag.json").read_text(encoding="utf-8"))
levels={item["meta"]["section_level"] for item in data}
assert levels <= {1,2,3}, f"unexpected section levels: {levels}"
assert 3 in levels, "no h3-level records found"
for i,item in enumerate(data):
    level=item["meta"]["section_level"]
    if level == 3:
        assert item["meta"].get("h3"), f"record {i} is level 3 but has no h3"
    if level == 2:
        assert item["meta"].get("h2"), f"record {i} is level 2 but has no h2"
    if level == 1:
        assert item["meta"].get("h1") or item["meta"].get("title"), f"record {i} is level 1 but has no title context"
print(f"granularity invariant ok: section levels={sorted(levels)}")'
```

Expected: Prints `granularity invariant ok: ...`.

- [ ] **Step 8: Run full build verification**

Run:

```bash
python3 scripts/build_rag.py build --force
python3 -m unittest tests.test_build_rag -v
python3 -m json.tool dist/jsonapi-rag.json >/tmp/jsonapi-rag.validated.json
```

Expected:

- All commands exit with status 0.
- `source/raw_html/` remains populated.
- `dist/jsonapi-rag.json` is regenerated and valid.

- [ ] **Step 9: Capture final counts**

Run:

```bash
python3 -c 'import json
from pathlib import Path
html=list(Path("source/raw_html").rglob("*.html"))
data=json.loads(Path("dist/jsonapi-rag.json").read_text(encoding="utf-8"))
hash_links=sum(1 for item in data if "#" in item["meta"]["reference_link"] and not item["meta"]["reference_link"].endswith("#"))
code_blocks=sum(1 for item in data if "```" in item["summary"])
print(f"html_files={len(html)}")
print(f"rag_records={len(data)}")
print(f"hash_reference_links={hash_links}/{len(data)}")
print(f"records_with_code_blocks={code_blocks}")'
```

Expected:

- `html_files` is greater than 0.
- `rag_records` is greater than 0.
- `hash_reference_links` equals total record count.
- `records_with_code_blocks` is greater than 0.

- [ ] **Step 10: Commit Task 5**

```bash
git add .gitignore scripts/build_rag.py tests
git commit -m "test: verify rag builder end to end"
```

## Self-Review

### Spec Coverage

- CLI commands `crawl`, `parse`, and `build`: covered by Tasks 1 and 5.
- Default paths `source/raw_html` and `dist/jsonapi-rag.json`: covered by Tasks 1, 4, and 5.
- Product version `8.0.2`: covered by Tasks 1, 4, and 5.
- HTML-only same-site crawling: covered by Tasks 1, 2, and 5.
- Raw HTML preservation: covered by Tasks 2 and 5.
- Main-content parsing: covered by Task 3.
- `h3` granularity with fallback: covered by Task 4 and Task 5.
- Code block preservation: covered by Task 3 and Task 5.
- Hash-level `reference_link`: covered by Task 4 and Task 5.
- `embed_title` without numeric heading prefixes and no `embed_titles`: covered by Task 4 and Task 5.
- Deterministic JSON array output: covered by Task 4.
- Full verification loop run by the agent: covered by Task 5.

### Placeholder Scan

No task contains `TBD`, `TODO`, "implement later", or unspecified test work. Each code-writing step includes concrete code or command content.

### Type Consistency

The function names used by later tasks match the interfaces defined in earlier tasks:

- `normalize_page_url`, `url_to_raw_path`, and `clean_heading` are defined in Task 1 and used later.
- `extract_page_links`, `parse_sitemap_urls`, `fetch_html`, and `crawl_pages` are defined in Task 2.
- `extract_main_content`, `node_to_markdown`, and `children_to_markdown` are defined in Task 3 and consumed by Task 4.
- `extract_sections` and `parse_raw_html` are defined in Task 4 and verified in Task 5.
