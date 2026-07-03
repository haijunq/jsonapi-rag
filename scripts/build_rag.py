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
