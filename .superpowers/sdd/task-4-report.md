# Task 4 Report: Section Extraction and RAG Record Generation

## Scope

Implemented Task 4 in the allowed files:

- `scripts/build_rag.py`
- `tests/test_build_rag.py`
- `tests/fixtures/no_h3_page.html`

## Requirements Applied

- Added section extraction helpers: `stable_slug`, `heading_anchor`, `extract_sections`, `parse_raw_html`.
- Reused existing interfaces: `extract_main_content`, `children_to_markdown`, `clean_heading`.
- Split records on the deepest available heading level among `h3`, `h2`, `h1`.
- Preserved nested `h4+` content inside section summaries.
- Generated RAG records with exact `feature` = `jsonapi_fortimanager` and caller-provided `product_version`.
- Wrote JSON output from `parse_raw_html`.
- Applied the plan correction:
  - `meta.source_path` is repository-relative, e.g. `source/raw_html/index.html`, even when parsing from an absolute temporary raw directory.
  - Root documentation links preserve the trailing slash form, e.g. `https://.../en/latest/#overview`.

## TDD Sequence

### RED

1. Added `tests/fixtures/no_h3_page.html` exactly as required by the brief.
2. Added failing `SectionExtractionTests` for:
   - `h3` splitting with retained `h4` summary content
   - `h2` fallback when no `h3` exists
   - repository-relative `meta.source_path` when parsing from an absolute raw directory
3. Ran:

```bash
python3 -m unittest tests.test_build_rag.SectionExtractionTests -v
```

Observed expected failure:

- import failed because `extract_sections` / `parse_raw_html` did not yet exist

### GREEN

Implemented in `scripts/build_rag.py`:

- `stable_slug`
- `heading_anchor`
- `ancestor_headings`
- `page_title_from_soup`
- `nodes_until_next_heading`
- `build_embed_title`
- `reference_link`
- `repo_relative_source_path`
- `source_path_to_page_url`
- `extract_sections`
- `parse_raw_html`

Also updated:

- `node_to_markdown` to emit fenced code blocks as ` ```json `
- CLI `parse` command to call `parse_raw_html`

### VERIFY GREEN

Focused verification:

```bash
python3 -m unittest tests.test_build_rag.SectionExtractionTests -v
```

Result: 3 tests passed.

Final verification:

```bash
python3 -m unittest tests.test_build_rag -v
```

Result: 14 tests passed.

## Implementation Notes

- Anchor selection prefers, in order:
  - heading `id`
  - parent `id`
  - headerlink/anchor href fragment
  - generated stable slug
- Section metadata includes:
  - `reference_link`
  - `title`
  - `page_title`
  - `section_level`
  - `embed_title`
  - `source_path`
  - `h1` / `h2` / `h3` when applicable
  - `generated_anchor` when a slug had to be synthesized
- Record `title` uses the documentation path under `/en/latest/` plus `#anchor`, defaulting to `index.html` for the root page.
- `parse_raw_html` raises `RuntimeError` if no records are produced.

## Files Changed

- `scripts/build_rag.py`
- `tests/test_build_rag.py`
- `tests/fixtures/no_h3_page.html`

## Concerns

- `build` remains unimplemented in `scripts/build_rag.py`. That is outside Task 4 as written.
- `repo_relative_source_path` falls back to the basename if a path has no `source/...` segment. Current tests and expected raw directory layout are covered.

## Commit

Commit attempted after implementation and verification. See final task status for whether sandbox permissions allowed it.

## Review Fixes

- `extract_sections` now normalizes `source_path` internally to repository-relative form before writing `meta.source_path`, so direct callers receive `source/raw_html/...` even when passing an absolute path.
- Root-page `reference_link` values now canonicalize `/en/latest/index.html` to `/en/latest/` before appending the fragment.
- `<pre>` blocks now keep plain fenced code by default and only add a language when it can be inferred safely from existing HTML classes such as `language-json` or `highlight-json`.
- Added direct regressions for:
  - absolute `source_path` plus root `page_url` passed directly to `extract_sections`
  - untyped `<pre>` markdown conversion

## Review Fix Verification

Ran:

```bash
python3 -m unittest tests.test_build_rag.SectionExtractionTests -v
python3 -m unittest tests.test_build_rag.MarkdownConversionTests -v
python3 -m unittest tests.test_build_rag -v
```

Results:

- `SectionExtractionTests`: 4 tests passed
- `MarkdownConversionTests`: 4 tests passed
- `tests.test_build_rag`: 16 tests passed
