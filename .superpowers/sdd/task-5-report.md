# Task 5 Report

## Summary

Implemented Task 5 changes in the owned files:

- Updated `.gitignore` to ignore generated outputs:
  - `source/raw_html/`
  - `dist/`
- Wired `build` in `scripts/build_rag.py` to run `crawl` and then `parse`.
- Added Task 5 verification coverage in `tests/test_build_rag.py`:
  - `ParseRawHtmlIntegrationTests.test_parse_raw_html_writes_json_array_with_required_invariants`
  - `CliTests.test_build_runs_crawl_then_parse_with_cli_arguments`
- Updated existing section extraction expectation so JSON-like `<pre>` blocks are emitted as `````json````` when language can be inferred from content.

## Local Verification Run

### 1. Full test suite

Command:

```bash
python3 -m unittest tests.test_build_rag -v
```

Result: PASS

- 18 tests ran
- 0 failures
- 0 errors

### 2. CLI help check

Command:

```bash
python3 scripts/build_rag.py --help
```

Result: PASS

Verified output includes:

- `crawl`
- `parse`
- `build`
- `--raw-dir`
- `--output`
- `--product-version`

## Live Crawl / Build Verification

### Crawl command attempted

Command:

```bash
python3 scripts/build_rag.py crawl --force
```

Observed result:

- Exit status: 0
- Output:

```text
crawl complete: seen=1 downloaded=0 skipped=0 failed=1
failed pages:
- https://how-to-fortimanager-api.readthedocs.io/en/latest/
```

Interpretation:

- No HTML files were downloaded in this environment.
- `source/raw_html/` was not created/populated.
- The live-site verification invariants from the brief cannot be completed here because the crawler could not fetch the base page.

### Build command attempted

Command:

```bash
python3 scripts/build_rag.py build --force
```

Observed result:

- `crawl` ran first as required.
- `parse` then failed because no raw HTML files were available.
- Error:

```text
RuntimeError: no RAG records produced from source/raw_html
```

Interpretation:

- The `build` wiring is correct.
- End-to-end live acceptance is blocked by the environment’s inability to fetch the source site, not by local code/test failures.

## Exact Commands For Controller To Run

Run these in an environment with working network access to complete the remaining acceptance steps from the brief:

```bash
python3 scripts/build_rag.py crawl --force
find source/raw_html -type f | head
find source/raw_html -type f \( -name '*.css' -o -name '*.js' -o -name '*.png' -o -name '*.jpg' -o -name '*.gif' -o -name '*.svg' -o -name '*.pdf' \)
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
python3 scripts/build_rag.py parse
python3 -m json.tool dist/jsonapi-rag.json >/tmp/jsonapi-rag.validated.json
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
grep -n '```' dist/jsonapi-rag.json | head
python3 -c 'import json
from pathlib import Path
data=json.loads(Path("dist/jsonapi-rag.json").read_text(encoding="utf-8"))
with_blocks=[item for item in data if "```" in item["summary"]]
assert with_blocks, "no fenced code blocks found in summaries"
assert any("\n" in item["summary"].split("```", 2)[1] for item in with_blocks if item["summary"].count("```") >= 2), "fenced code blocks do not appear to preserve line breaks"
print(f"code block invariant ok: {len(with_blocks)} records contain fenced code blocks")'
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
python3 scripts/build_rag.py build --force
python3 -m unittest tests.test_build_rag -v
python3 -m json.tool dist/jsonapi-rag.json >/tmp/jsonapi-rag.validated.json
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

## Commit

Created commit:

- `test: verify rag builder end to end`
