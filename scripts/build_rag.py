#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import time
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

import requests
from bs4 import BeautifulSoup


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
        print("parse is not implemented yet")
        return 0
    if args.command == "build":
        print("build is not implemented yet")
        return 0
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
