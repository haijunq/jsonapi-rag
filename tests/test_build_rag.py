import argparse
import contextlib
import io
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
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parser.parse_args(["unknown"])


if __name__ == "__main__":
    unittest.main()
