#!/usr/bin/env python3
from __future__ import annotations

import argparse
import contextlib
import json
import re
import time
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

import requests
from bs4 import BeautifulSoup, NavigableString, Tag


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
    if parsed.path.endswith("/index.html"):
        parsed = parsed._replace(path=parsed.path[: -len("index.html")])
    parsed = parsed._replace(query="")
    return parsed.geturl()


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
    cleaned = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", compact).strip()
    if cleaned.lower() in {"<no title>", "no title"}:
        return ""
    return cleaned


def extract_main_content(soup: BeautifulSoup) -> Tag | BeautifulSoup:
    for selector in (
        "main",
        "article",
        "div[role='main']",
        "div.document",
        "div.body",
    ):
        found = soup.select_one(selector)
        if found:
            for remove in found.select("script, style, nav, footer, aside, form, .wy-breadcrumbs, .rst-footer-buttons"):
                remove.decompose()
            return found
    body = soup.body or soup
    for remove in body.select("script, style, nav, footer, aside, form, .wy-breadcrumbs, .rst-footer-buttons"):
        remove.decompose()
    return body


def normalize_text(text: str) -> str:
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


def inline_text(node: object) -> str:
    if isinstance(node, NavigableString):
        return str(node)
    if not isinstance(node, Tag):
        return ""
    if node.name == "code":
        return f"`{node.get_text('', strip=False).strip()}`"
    return "".join(inline_text(child) for child in node.children)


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
        title = clean_heading(node.get_text(" ", strip=True))
        if not title:
            return ""
        return f"{'#' * level} {title}"
    if name == "p":
        return normalize_text(inline_text(node))
    if name == "pre":
        code = node.get_text("\n", strip=False).strip("\n")
        language = infer_code_language(node)
        fence = f"```{language}" if language else "```"
        return f"{fence}\n{code}\n```"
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


def infer_code_language(pre: Tag) -> str | None:
    candidates: list[Tag] = [pre]
    code_child = pre.find("code")
    if isinstance(code_child, Tag):
        candidates.append(code_child)
    parent = pre.parent if isinstance(pre.parent, Tag) else None
    if parent:
        candidates.append(parent)
        grandparent = parent.parent if isinstance(parent.parent, Tag) else None
        if grandparent:
            candidates.append(grandparent)

    for candidate in candidates:
        for class_name in candidate.get("class", []):
            match = re.search(r"(?:language|highlight)-([a-z0-9_+-]+)$", class_name, re.IGNORECASE)
            if match:
                return match.group(1).lower()
    code = pre.get_text("\n", strip=False).strip()
    if code:
        with contextlib.suppress(json.JSONDecodeError):
            json.loads(code)
            return "json"
    return None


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
    current: Tag | None = heading
    current_level = int(heading.name[1])
    while current:
        previous = current.find_previous(["h1", "h2", "h3"])
        if not previous:
            break
        level = int(previous.name[1])
        if level < current_level and level not in context:
            context[level] = clean_heading(previous.get_text(" ", strip=True))
        current = previous
    return context


def page_title_from_soup(soup: BeautifulSoup, h1: str | None) -> str:
    if h1:
        return h1
    if soup.title:
        title = clean_heading(soup.title.get_text(" ", strip=True).split(" - ")[0])
        if title:
            return title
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


def reference_link(page_url: str, anchor: str) -> str:
    return f"{canonical_page_url(page_url)}#{anchor}"


def canonical_page_url(page_url: str) -> str:
    parsed = urlparse(page_url)
    if parsed.path.endswith("/index.html"):
        path = parsed.path[: -len("index.html")]
        parsed = parsed._replace(path=path)
    return parsed.geturl()


def repo_relative_source_path(source_path: Path) -> Path:
    parts = source_path.parts
    try:
        index = parts.index("source")
    except ValueError:
        return Path(source_path.name)
    return Path(*parts[index:])


def source_path_to_page_url(source_path: Path, raw_dir: Path, base_url: str) -> str:
    relative = source_path.relative_to(raw_dir).as_posix()
    if relative == "index.html":
        return base_url
    return urljoin(base_url, relative)


def extract_sections(html: str, page_url: str, source_path: Path, product_version: str) -> list[dict[str, object]]:
    soup = BeautifulSoup(html, "lxml")
    main = extract_main_content(soup)
    headings = [
        heading
        for heading in main.find_all(["h1", "h2", "h3"])
        if clean_heading(heading.get_text(" ", strip=True))
    ]
    split_level = 0
    for candidate in (3, 2, 1):
        if any(heading.name == f"h{candidate}" for heading in headings):
            split_level = candidate
            break

    source_path_text = repo_relative_source_path(source_path).as_posix()
    path_part = urlparse(page_url).path.removeprefix("/en/latest/").lstrip("/") or "index.html"

    if not split_level:
        markdown = children_to_markdown(list(main.children))
        if not markdown.strip():
            return []
        title = page_title_from_soup(soup, None)
        anchor = stable_slug(title)
        return [{
            "title": f"{path_part}#{anchor}",
            "summary": f"# {title}\n\n{markdown}".strip(),
            "feature": "jsonapi_fortimanager",
            "product_version": product_version,
            "meta": {
                "reference_link": reference_link(page_url, anchor),
                "title": title,
                "page_title": title,
                "section_level": 1,
                "embed_title": f"{title}.",
                "source_path": source_path_text,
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
        meta: dict[str, object] = {
            "reference_link": reference_link(page_url, anchor),
            "title": title,
            "page_title": page_title,
            "section_level": split_level,
            "embed_title": build_embed_title(title, context_values),
            "source_path": source_path_text,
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
        try:
            html = path.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            print(f"warning: skipping unreadable HTML file {path}: {exc}")
            continue
        page_url = source_path_to_page_url(path, raw_dir, base_url)
        source_path = repo_relative_source_path(path)
        records.extend(extract_sections(html, page_url, source_path, product_version))
    if not records:
        raise RuntimeError(f"no RAG records produced from {raw_dir}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"parse complete: records={len(records)} output={output}")
    return records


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
        crawl_pages(args.base_url, Path(args.raw_dir), args.force, args.delay, args.timeout)
        return 0
    if args.command == "parse":
        parse_raw_html(Path(args.raw_dir), Path(args.output), args.base_url, args.product_version)
        return 0
    if args.command == "build":
        crawl_pages(args.base_url, Path(args.raw_dir), args.force, args.delay, args.timeout)
        parse_raw_html(Path(args.raw_dir), Path(args.output), args.base_url, args.product_version)
        return 0
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
