# Task 3 Report

Implemented HTML-to-Markdown conversion for the RAG builder.

## Changes

- Added `extract_main_content(soup: BeautifulSoup) -> Tag | BeautifulSoup` to select the document body and remove shell navigation/footer elements.
- Added `node_to_markdown(node: object) -> str` and `children_to_markdown(nodes: list[object]) -> str` for headings, paragraphs, inline code, lists, fenced code blocks, blockquotes, and tables.
- Added `tests/fixtures/sample_page.html` with navigation shell, content section, code, list, preformatted JSON, and a table.
- Added regression tests covering main-content extraction and Markdown conversion output.

## Verification

- `python3 -m unittest tests.test_build_rag.MarkdownConversionTests -v`
- `python3 -m unittest tests.test_build_rag -v`

Both commands passed.
