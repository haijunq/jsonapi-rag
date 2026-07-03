import argparse
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup
from scripts.build_rag import (
    DEFAULT_BASE_URL,
    children_to_markdown,
    build_parser,
    clean_heading,
    extract_sections,
    extract_main_content,
    extract_page_links,
    is_static_asset,
    main,
    parse_raw_html,
    parse_sitemap_urls,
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
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/",
        )
        self.assertEqual(
            normalize_page_url("002_objects_management/002_objects_management.html#metadata", DEFAULT_BASE_URL),
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/002_objects_management/002_objects_management.html",
        )
        self.assertEqual(
            normalize_page_url("index.html?utm_source=test#intro", DEFAULT_BASE_URL),
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/",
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
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parser.parse_args(["unknown"])

    def test_build_runs_crawl_then_parse_with_cli_arguments(self):
        with patch("scripts.build_rag.crawl_pages") as crawl_pages, patch("scripts.build_rag.parse_raw_html") as parse_raw_html:
            status = main(["build", "--force", "--delay", "0.0", "--timeout", "3"])

        self.assertEqual(status, 0)
        crawl_pages.assert_called_once_with(DEFAULT_BASE_URL, Path("source/raw_html"), True, 0.0, 3.0)
        parse_raw_html.assert_called_once_with(
            Path("source/raw_html"),
            Path("dist/jsonapi-rag.json"),
            DEFAULT_BASE_URL,
            "8.0.2",
        )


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
                "https://how-to-fortimanager-api.readthedocs.io/en/latest/",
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
                "https://how-to-fortimanager-api.readthedocs.io/en/latest/",
                "https://how-to-fortimanager-api.readthedocs.io/en/latest/intro.html",
            },
        )


class MarkdownConversionTests(unittest.TestCase):
    def test_main_content_excludes_navigation_shell(self):
        html = Path("tests/fixtures/sample_page.html").read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "lxml")
        main = extract_main_content(soup)
        text = main.get_text(" ", strip=True)
        self.assertIn("How to add metadata", text)
        self.assertNotIn("Navigation should not appear", text)
        self.assertNotIn("Footer should not appear", text)

    def test_main_content_falls_back_to_body_without_truncating_sections(self):
        html = """
        <!doctype html>
        <html>
          <body>
            <nav>Shell nav</nav>
            <section id="intro"><h1>Intro</h1><p>First section text.</p></section>
            <section id="details"><h1>Details</h1><p>Second section text.</p></section>
            <footer>Shell footer</footer>
          </body>
        </html>
        """
        soup = BeautifulSoup(html, "lxml")
        main = extract_main_content(soup)
        text = main.get_text(" ", strip=True)
        self.assertIn("Intro", text)
        self.assertIn("First section text.", text)
        self.assertIn("Details", text)
        self.assertIn("Second section text.", text)
        self.assertNotIn("Shell nav", text)
        self.assertNotIn("Shell footer", text)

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

    def test_children_to_markdown_leaves_pre_without_language_untyped(self):
        soup = BeautifulSoup("<div><pre>not json</pre></div>", "lxml")
        markdown = children_to_markdown(list(soup.div.children))
        self.assertIn("```\nnot json\n```", markdown)
        self.assertNotIn("```json", markdown)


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
        self.assertEqual(
            records[0]["meta"]["reference_link"],
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/#overview",
        )
        self.assertIn("## Overview", records[0]["summary"])

    def test_extract_sections_normalizes_absolute_source_path_and_root_reference_link(self):
        html = Path("tests/fixtures/no_h3_page.html").read_text(encoding="utf-8")
        records = extract_sections(
            html,
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/index.html",
            Path("/tmp/task-4/source/raw_html/index.html"),
            "8.0.2",
        )
        self.assertEqual(records[0]["meta"]["source_path"], "source/raw_html/index.html")
        self.assertEqual(
            records[0]["meta"]["reference_link"],
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/#overview",
        )

    def test_extract_sections_does_not_emit_blank_heading_metadata(self):
        html = """
        <!doctype html>
        <html>
          <head><title>&lt;no title&gt; - FortiManager API</title></head>
          <body>
            <div role="main" class="document">
              <section id="jb-print-docs-body">
                <h1><no title></h1>
                <p>Table of contents</p>
              </section>
            </div>
          </body>
        </html>
        """
        records = extract_sections(
            html,
            "https://how-to-fortimanager-api.readthedocs.io/en/latest/002_objects_management/index.html",
            Path("source/raw_html/002_objects_management/index.html"),
            "8.0.2",
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["meta"]["title"], "Untitled")
        self.assertEqual(records[0]["meta"]["embed_title"], "Untitled.")
        self.assertNotIn("# \n", records[0]["summary"])

    def test_parse_raw_html_writes_repo_relative_source_path_from_absolute_raw_dir(self):
        fixture = Path("tests/fixtures/no_h3_page.html").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir) / "source" / "raw_html"
            page_path = raw_dir / "index.html"
            page_path.parent.mkdir(parents=True, exist_ok=True)
            page_path.write_text(fixture, encoding="utf-8")
            output = Path(tmpdir) / "dist" / "jsonapi-rag.json"

            with contextlib.redirect_stdout(io.StringIO()):
                records = parse_raw_html(
                    raw_dir,
                    output,
                    "https://how-to-fortimanager-api.readthedocs.io/en/latest/",
                    "8.0.2",
                )

            written = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(records, written)
            self.assertEqual(records[0]["meta"]["source_path"], "source/raw_html/index.html")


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
            with contextlib.redirect_stdout(io.StringIO()):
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

    def test_parse_raw_html_warns_and_skips_unreadable_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_dir = root / "source" / "raw_html"
            output = root / "dist" / "jsonapi-rag.json"
            nested = raw_dir / "002_objects_management"
            nested.mkdir(parents=True)
            valid = nested / "002_objects_management.html"
            broken = raw_dir / "broken.html"
            valid.write_text(Path("tests/fixtures/sample_page.html").read_text(encoding="utf-8"), encoding="utf-8")
            broken.write_text("<html></html>", encoding="utf-8")

            original_read_text = Path.read_text

            def read_text_with_error(path, *args, **kwargs):
                if Path(path) == broken:
                    raise OSError("permission denied")
                return original_read_text(path, *args, **kwargs)

            with patch("pathlib.Path.read_text", read_text_with_error), contextlib.redirect_stdout(io.StringIO()) as stdout:
                records = parse_raw_html(raw_dir, output, DEFAULT_BASE_URL, "8.0.2")

            self.assertEqual(len(records), 1)
            self.assertIn("warning: skipping unreadable HTML file", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
