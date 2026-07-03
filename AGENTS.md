# AGENTS.md

## Project Purpose

This repository builds a RAG-ready JSON dataset from the FortiManager JSON API documentation at:

https://how-to-fortimanager-api.readthedocs.io/en/latest/

The main implementation is `scripts/build_rag.py`. It crawls in-scope HTML pages, saves raw HTML locally, parses documentation sections, and writes a JSON array for downstream embedding.

## Important Paths

- `scripts/build_rag.py`: crawler, parser, CLI, and output writer.
- `tests/test_build_rag.py`: unit and integration tests.
- `tests/fixtures/`: local HTML fixtures for parser tests.
- `source/raw_html/`: generated raw HTML crawl output. Do not commit.
- `dist/jsonapi-rag.json`: generated RAG JSON output. Do not commit.
- `docs/rag-example.json`: example target record shape.
- `docs/superpowers/specs/`: approved design spec.
- `docs/superpowers/plans/`: implementation plan.

## Commands

Run tests:

```bash
python3 -m unittest tests.test_build_rag -v
```

Show CLI help:

```bash
python3 scripts/build_rag.py --help
```

Crawl only:

```bash
python3 scripts/build_rag.py crawl --force --delay 0
```

Parse only:

```bash
python3 scripts/build_rag.py parse
```

Full build:

```bash
python3 scripts/build_rag.py build --force --delay 0
```

Validate generated JSON:

```bash
python3 -m json.tool dist/jsonapi-rag.json >/tmp/jsonapi-rag.validated.json
```

## Behavioral Requirements

- Only crawl HTML pages under `https://how-to-fortimanager-api.readthedocs.io/en/latest/`.
- Do not download images, CSS, JavaScript, PDFs, fonts, or other static assets.
- Do not follow external links.
- Save raw HTML under `source/raw_html/`.
- Write the final JSON array to `dist/jsonapi-rag.json`.
- Default `product_version` is `8.0.2`.
- Top-level `feature` must be `jsonapi_fortimanager`.
- Every output record must have a hash-level `meta.reference_link`.
- `meta.source_path` must be repository-relative, for example `source/raw_html/index.html`.
- Do not output `embed_titles`; use `meta.embed_title`.
- Strip numeric heading prefixes from metadata headings and `embed_title`.
- Preserve code examples as fenced code blocks in `summary`.

## Section Splitting Rules

- If a page has `h3`, split records by `h3`.
- If a page has no `h3`, fall back to `h2`.
- If a page has no `h2`, fall back to `h1`.
- If a page has no usable headings, treat the whole main content as one record.
- When splitting by `h3`, keep `h4`, `h5`, and `h6` content inside the parent `h3` record.
- Ignore empty Sphinx print headings such as `<no title>`.

## Output Shape

Each record should follow this structure:

```json
{
  "title": "002_objects_management/002_objects_management.html#metadata",
  "summary": "Markdown-like content with preserved code blocks.",
  "feature": "jsonapi_fortimanager",
  "product_version": "8.0.2",
  "meta": {
    "reference_link": "https://how-to-fortimanager-api.readthedocs.io/en/latest/002_objects_management/002_objects_management.html#metadata",
    "title": "How to add metadata",
    "page_title": "Objects management",
    "h1": "Objects management",
    "h2": "Objects",
    "h3": "How to add metadata",
    "section_level": 3,
    "embed_title": "How to add metadata. Context: Objects, Objects management.",
    "source_path": "source/raw_html/002_objects_management/002_objects_management.html"
  }
}
```

## Final Verification Checklist

After changing crawler or parser behavior, run:

```bash
python3 -m unittest tests.test_build_rag -v
python3 scripts/build_rag.py build --force --delay 0
python3 -m json.tool dist/jsonapi-rag.json >/tmp/jsonapi-rag.validated.json
```

Then verify:

```bash
python3 -c 'import json, re
from pathlib import Path
data=json.loads(Path("dist/jsonapi-rag.json").read_text(encoding="utf-8"))
assert isinstance(data, list) and data
for i,item in enumerate(data):
    assert item["feature"] == "jsonapi_fortimanager", i
    assert item["product_version"] == "8.0.2", i
    assert item["summary"].strip(), i
    meta=item["meta"]
    assert meta["reference_link"].startswith("https://how-to-fortimanager-api.readthedocs.io/en/latest/"), i
    assert "#" in meta["reference_link"] and not meta["reference_link"].endswith("#"), i
    assert meta["source_path"].startswith("source/raw_html/"), i
    assert not re.match(r"^\s*\d+(?:\.\d+)*\.?\s+", meta["embed_title"]), i
print(f"records={len(data)}")'
```

Also confirm no static assets were downloaded:

```bash
find source/raw_html -type f \( -name '*.css' -o -name '*.js' -o -name '*.png' -o -name '*.jpg' -o -name '*.gif' -o -name '*.svg' -o -name '*.pdf' \)
```

The static asset command should print nothing.

## Development Notes

- Keep the implementation in `scripts/build_rag.py` unless there is a clear reason to split modules.
- Keep tests fixture-driven and network-free.
- Network access is only needed for live crawl/build verification.
- Generated `source/raw_html/` and `dist/` artifacts are intentionally ignored by git.
- Do not commit `__pycache__`, `.pyc`, `.DS_Store`, or Superpowers scratch review files.
