# FortiManager JSON API RAG Builder Design

## Goal

Build a Python-based crawler and parser for the FortiManager JSON API documentation at:

https://how-to-fortimanager-api.readthedocs.io/en/latest/

The tool will download only in-site HTML pages, save the raw HTML locally, parse the documentation content into RAG-ready JSON records, and write a single JSON array to `dist/jsonapi-rag.json`.

## Non-Goals

- Do not download images, CSS, JavaScript, PDFs, or other static assets.
- Do not follow external links.
- Do not use a large language model during crawling or parsing.
- Do not generate embeddings in this phase.
- Do not split sections smaller than `h3` when `h3` exists.

## Script Interface

Implement one script:

```bash
python3 scripts/build_rag.py crawl
python3 scripts/build_rag.py parse
python3 scripts/build_rag.py build
```

Default parameters:

```text
--base-url https://how-to-fortimanager-api.readthedocs.io/en/latest/
--raw-dir source/raw_html
--output dist/jsonapi-rag.json
--product-version 8.0.2
--delay 0.2
--timeout 20
```

Optional behavior:

```text
--force    Re-download existing HTML files during crawl.
```

## Data Flow

### `crawl`

1. Start at `--base-url`.
2. Discover candidate pages using available site structure:
   - sitemap if available,
   - ReadTheDocs/Sphinx toctree links,
   - same-site links found in downloaded HTML pages.
3. Keep only URLs that:
   - are under the same origin,
   - are under `/en/latest/`,
   - resolve to HTML pages,
   - do not point to static assets or external sites.
4. Save each HTML page under `source/raw_html/`, mapping URL paths to local paths.
5. Skip existing files unless `--force` is set.
6. Continue after individual download failures and print a final warning summary.

### `parse`

1. Read only local files from `source/raw_html/`.
2. Extract the main documentation content and ignore navigation, sidebars, footer, scripts, styles, and search UI.
3. Split each page into RAG records:
   - If the page has `h3`, split on `h3`.
   - If the page has no `h3`, split on `h2`.
   - If the page has no `h2`, split on `h1`.
   - If the page has no usable headings, treat the whole main content as one record.
4. When splitting on `h3`, include `h4`, `h5`, and `h6` content inside the nearest parent `h3` record.
5. Preserve code examples using fenced code blocks in `summary`.
6. Write the JSON array to `dist/jsonapi-rag.json`.

### `build`

Run `crawl`, then `parse`, with the same options.

## Output Record Shape

Each output record must follow this shape:

```json
{
  "title": "002_objects_management/002_objects_management.html#metadata",
  "summary": "How to add metadata\n\nMarkdown-like content with preserved code blocks.",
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

Required top-level fields:

- `title`
- `summary`
- `feature`
- `product_version`
- `meta`

Required `meta` fields:

- `reference_link`
- `title`
- `page_title`
- `section_level`
- `embed_title`
- `source_path`

Optional `meta` fields:

- `h1`
- `h2`
- `h3`
- `generated_anchor`

## Heading Cleanup

Human-facing and embedding metadata should remove numeric heading prefixes.

Examples:

```text
3.1. Objects -> Objects
3.1.1. How to add metadata -> How to add metadata
```

Rules:

- `meta.title`, `meta.h1`, `meta.h2`, and `meta.h3` use cleaned heading text.
- `meta.embed_title` uses cleaned heading text.
- `title` and `meta.reference_link` preserve URL path and hash, not cleaned text.
- If an anchor hash exists in the source HTML, use the source hash.
- If no source hash exists, generate a stable slug and set `meta.generated_anchor` to `true`.

## Embedding Text Convention

This project does not create embeddings yet, but output should make the future embedding input obvious.

Recommended future embedding input:

```python
embedding_text = item["meta"]["embed_title"] + "\n\n" + item["summary"]
```

`meta.embed_title` should place the current section first, then upper-level context:

```text
How to add metadata. Context: Objects, Objects management.
```

If no useful parent context exists:

```text
How to add metadata.
```

Do not include `embed_titles`; it duplicates `h1`/`h2`/`h3` and is easy to misuse.

## Summary Formatting

The parser should convert HTML content into readable Markdown-like text:

- Paragraphs become text paragraphs separated by blank lines.
- Lists become Markdown lists.
- Tables become Markdown tables when practical, otherwise compact row text.
- `pre` and `code` blocks become fenced code blocks.
- Inline code remains wrapped in backticks.
- The current section title appears at the top of `summary`.
- Navigation text, "previous/next" links, search controls, and footer text are excluded.

## Error Handling

Crawler behavior:

- Skip non-HTML responses.
- Skip URLs outside `--base-url` scope.
- Warn and continue on failed downloads.
- Print a final count of downloaded, skipped, and failed pages.

Parser behavior:

- Warn and skip unreadable HTML files.
- Warn and skip files with no usable main content.
- Warn when a record cannot get a source anchor and must use a generated anchor.
- Continue parsing other files after a single file failure.

Output behavior:

- Create `dist/` automatically.
- Write UTF-8 JSON with indentation.
- Produce deterministic ordering by source path and section order.
- Fail the command if no records are produced.

## Verification Plan

The implementation is not complete until the agent runs the full verification loop below and reports the results.
Every command in this section is part of the acceptance criteria, not optional documentation.

### 1. Static Help Check

Command:

```bash
python3 scripts/build_rag.py --help
```

Expected:

- Shows the three commands: `crawl`, `parse`, and `build`.
- Shows defaults for `--raw-dir`, `--output`, and `--product-version`.
- Exits with status 0.

### 2. Crawl Verification

Command:

```bash
python3 scripts/build_rag.py crawl --force
```

Expected filesystem results:

- `source/raw_html/` exists.
- At least one `.html` file exists under `source/raw_html/`.
- No downloaded file has a static asset extension such as `.css`, `.js`, `.png`, `.jpg`, `.gif`, `.svg`, or `.pdf`.

Expected content checks:

- Saved files contain HTML document content.
- Saved paths correspond to pages under `/en/latest/`.
- No external-domain content is saved.

Suggested verification commands:

```bash
find source/raw_html -type f | head
find source/raw_html -type f \( -name '*.css' -o -name '*.js' -o -name '*.png' -o -name '*.jpg' -o -name '*.gif' -o -name '*.svg' -o -name '*.pdf' \)
```

Pass condition:

- The first command lists HTML files.
- The second command prints nothing.
- The crawl command reports at least one downloaded or existing HTML page.

Required crawl invariant check:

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

### 3. Parse Verification

Command:

```bash
python3 scripts/build_rag.py parse
```

Expected filesystem results:

- `dist/jsonapi-rag.json` exists.
- The file is valid JSON.
- The top-level JSON value is an array.
- The array has at least one record.

Expected record checks:

- Every record has `title`, `summary`, `feature`, `product_version`, and `meta`.
- Every `feature` equals `jsonapi_fortimanager`.
- Every `product_version` equals `8.0.2` unless explicitly overridden.
- Every `meta.reference_link` starts with `https://how-to-fortimanager-api.readthedocs.io/en/latest/`.
- Every `meta.reference_link` contains `#`.
- Every `meta.source_path` starts with `source/raw_html/`.
- Every `meta.embed_title` does not start with a numeric prefix such as `3.1.` or `3.1.1.`.
- Every `summary` is non-empty.

Suggested verification command:

```bash
python3 -m json.tool dist/jsonapi-rag.json >/tmp/jsonapi-rag.validated.json
```

Required parse invariant check:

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

Pass condition:

- JSON validation succeeds.
- All record invariants pass.

### 4. Code Example Preservation Verification

Command:

```bash
python3 scripts/build_rag.py parse
```

Expected:

- At least one record contains a fenced code block in `summary`.
- Code blocks retain line breaks and indentation.

Suggested verification:

```bash
grep -n '```' dist/jsonapi-rag.json | head
```

Required code-block invariant check:

```bash
python3 -c 'import json
from pathlib import Path
data=json.loads(Path("dist/jsonapi-rag.json").read_text(encoding="utf-8"))
with_blocks=[item for item in data if "```" in item["summary"]]
assert with_blocks, "no fenced code blocks found in summaries"
assert any("\n" in item["summary"].split("```", 2)[1] for item in with_blocks if item["summary"].count("```") >= 2), "fenced code blocks do not appear to preserve line breaks"
print(f"code block invariant ok: {len(with_blocks)} records contain fenced code blocks")'
```

Pass condition:

- The command prints at least one fenced code block marker.
- Manual spot-check confirms JSON/RPC examples remain readable.

### 5. Section Granularity Verification

Command:

```bash
python3 scripts/build_rag.py parse
```

Expected:

- Pages with `h3` produce records at `section_level: 3`.
- `h4` and deeper headings do not create independent records when a parent `h3` exists.
- Pages without `h3` may produce `section_level: 2` or `section_level: 1` fallback records.

Suggested validation:

- Inspect records from a known page that contains `h3` and deeper headings.
- Confirm `meta.reference_link` points to the `h3` hash.
- Confirm child `h4` content is inside the parent `h3` record `summary`.

Required granularity invariant check:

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

Pass condition:

- The output follows the configured split policy.

### 6. Build Verification

Command:

```bash
python3 scripts/build_rag.py build --force
```

Expected:

- Crawl and parse both run.
- `source/raw_html/` is populated.
- `dist/jsonapi-rag.json` is regenerated.
- All Parse Verification checks still pass after a fresh crawl.

Pass condition:

- Command exits with status 0.
- Output JSON passes all invariant checks.
- The required crawl, parse, code-block, and granularity invariant checks all pass after `build --force`.

### 7. Final Completion Criteria

The task is complete only when:

- `scripts/build_rag.py` exists.
- `source/raw_html/` contains crawled HTML from the target site.
- `dist/jsonapi-rag.json` exists and is a valid JSON array.
- The verification loop above has been run by the agent.
- The agent reports:
  - number of HTML files crawled,
  - number of RAG records produced,
  - whether all records have hash-level `reference_link`,
  - whether code block preservation was confirmed,
  - any warnings or skipped pages.
