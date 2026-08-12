# ocr-api — Vezilka OCR engine (onboarding)

A standalone **FastAPI service** that OCRs a document with the **dots.ocr flow** and
returns a **searchable PDF**. It is the private engine behind the vezilka public OCR API:
the vezilka Django backend (on a separate host) calls this engine **over Tailscale**; end
users / professors never hit it directly.

Runs on the GPU box **`vezilka-gpu-2`** (RTX 5080 16 GB). Recognition is served by a
**vLLM** instance (colleague-managed) at `127.0.0.1:8000`; geometry (docTR) runs on CPU.

Lives in the vezilka monorepo at `ocr-api/` (sibling of `vezilka-be/` / `vezilka-fe/`) but is
deployed and run on the GPU box, **not** the data-platform host. The pure functions under
`app/vendored/` are copied from `../vezilka-be/donations/ocr_scripts/` — keep them in sync.

## What it does (pipeline)
Per page: rasterize (PyMuPDF @300dpi) → `letterbox_image` to a fixed **2480×3508** canvas →
**dots.ocr** (vLLM, block bbox + text + reading order) → **docTR** word boxes (CPU) →
**fusion** (map block text onto word boxes) → per-page word JSON → `json_to_searchable_pdf`
→ fitz-merge to `final_searchable.pdf`. Async: submit → poll → download.

## The output contract (must stay identical to vezilka)
Per page: `{page, imageWidth:2480, imageHeight:3508, words:[{id, text, bbox:{x,y,w,h},
confidence}]}` — pixel space is the 2480×3508 standardized canvas; `bbox` is `{x,y,w,h}`
(top-left + size), `confidence` 0–100. This is exactly what `json_to_searchable_pdf`
consumes and what the vezilka pipeline's `page_N.json` uses, so the same output later drops
into the doniraj `ocr_page_batch` integration with no remapping.

## Layout
```
app/main.py          FastAPI: routes + X-API-Key auth + worker lifespan
app/worker.py        single async worker (concurrency=1); runs the blocking pipeline in a thread
app/jobs.py          SQLite job store (queued/processing/ready/failed); resumes after restart
app/ocr_core.py      the per-document pipeline; lazy-loads DotsOCRParser + docTR
app/fusion.py        dots.ocr blocks + docTR words -> word JSON  ← the novel piece
app/charseg.py       word box -> character boxes (CV, CPU-only)  ← the other novel piece
app/levels.py        assembles block/word/char payloads + quality diagnostics
app/coords.py        original <-> standardized (2480x3508) affine map
app/settings.py      env-driven config (recognition backend, limits, paths, API keys)
tests/               pytest suite: `~/dots.ocr/.venv/bin/python -m pytest tests/ -q`
app/vendored/        pure functions copied from vezilka (KEEP CONTRACT-COMPATIBLE):
  letterbox.py         letterbox_image()          (from tesseract_flow.py)
  searchable_pdf.py    json_to_searchable_pdf()   (from json_to_searchable_pdf.py)
deploy/ocr-api.service  systemd unit
data/jobs/<id>/      per-job workdir: input.*, pages/*.png, pages/*.json, final_searchable.pdf
```

## API
- `POST /v1/jobs` (multipart `file`, `.pdf/.png/.jpg/.jpeg`) → `{jobId, status:"queued"}`
- `GET /v1/jobs/{id}` → `{status, pageCount, processedPages, error}`
- `GET /v1/jobs/{id}/pdf` → searchable PDF (409 until `ready`)
- `GET /v1/jobs/{id}/json` → combined word JSON
- `GET /health` (no auth)

Every route except `/health` requires header `X-API-Key` (see `OCR_API_KEYS`).

## Run it
Prereq: the vLLM server must be up at `127.0.0.1:8000` (colleague's docker stack —
`docker compose ps` in `/home/andrea.stevanoska/projects/doc-ocr`).
```bash
cd <monorepo>/ocr-api         # this directory
cp .env.example .env          # set OCR_API_KEYS
OCR_API_KEYS=dev-key ~/dots.ocr/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8080
```
Smoke test:
```bash
curl -s -H "X-API-Key: dev-key" -F file=@sample.png http://127.0.0.1:8080/v1/jobs   # -> jobId
curl -s -H "X-API-Key: dev-key" http://127.0.0.1:8080/v1/jobs/<id>                  # poll to ready
curl -s -H "X-API-Key: dev-key" http://127.0.0.1:8080/v1/jobs/<id>/pdf -o out.pdf
# verify searchable (no pdftotext needed):
~/dots.ocr/.venv/bin/python -c "import pymupdf as f;d=f.open('out.pdf');print(len(d[0].get_text()))"
```

## Setup / dependencies
Two options:
- **Reuse the dots.ocr venv (what we did):** `~/dots.ocr/.venv` already has torch, doctr,
  dots_ocr, fastapi, uvicorn, pymupdf, pillow, numpy — only `reportlab` + `python-bidi` were
  added. Fast, no torch reinstall.
- **Fresh venv:** `python3.12 -m venv .venv && . .venv/bin/activate && pip install -r
  requirements.txt && pip install -e ~/dots.ocr` (pulls torch — heavy).

System: the DejaVu font for the PDF text layer — `sudo apt install fonts-dejavu-core`
(path already probed by `searchable_pdf.py`; or set `OCR_FONT_PATH`). docTR downloads its
`db_resnet50` weights on first run (needs internet; then cached in `~/.cache/doctr`).

## Backend config (vLLM now, LiteLLM later)
Recognition endpoint is env-driven (`OCR_LLM_IP/PORT/MODEL/API_KEY`). Today: vLLM direct,
no key. If the team fronts vLLM with **LiteLLM**, just repoint these env vars — both are
OpenAI-compatible. Caveat: `DotsOCRParser` connects with no auth, so LiteLLM's virtual key
may need a small wrapper; verify LiteLLM passes multimodal image inputs + sampling params.

## Multi-level boxes (block / word / character)

`fuse_page_levels()` emits **blocks** (dots.ocr's layout, which fusion already computed and
used to discard) alongside words, and `charseg.segment_word()` subdivides each word box
into **characters**. Wired to the **"Block / Word / Char" tab** in `~/dots.ocr/demo/demo_gradio.py`
(port 7861) — the algorithm is here so it is version-controlled and tested; the UI only wires it.

**docTR cannot do character boxes** — this was checked against the installed source, so
don't re-litigate it: every detection arch is binary text/no-text segmentation whose
contours are *inflated* by `unclip_ratio=1.5` (no sub-word head, and `bin_thresh`/`box_thresh`
change tightness, not granularity); the CTC-logit route (`return_model_output=True` →
`out["out_map"]`) is real but every pretrained recognition checkpoint uses `VOCABS["french"]`,
which has zero Cyrillic; attention maps are computed then discarded. Tesseract, the one tool
with a true symbol-level API, is not installed on this box.

So characters come from **constrained CV subdivision**: Otsu-binarize the word crop (not
adaptive — the crop is one line fragment, so illumination is already constant and adaptive
just amplifies noise in the inter-glyph gaps), take a vertical projection profile, and snap
each font-metric seed to the nearest genuine ink valley. Search windows are clamped so they
cannot overlap, which makes cuts monotonic by construction. Per-cut fallback to the metric
seed yields the `source` field: `projection` (all cuts hit real valleys) → `hybrid` → `metrics`
(pure proportional split). `metrics` is a quality level, never a failure.

`fuse_page`'s output is **FROZEN** — vezilka consumes it as `page_N.json` and `word_N` ids are
what user edits are keyed to. `tests/test_fusion.py` holds a golden captured from a real page;
regenerate with `tests/capture_fixture.py` (needs vLLM). **Never add keys to `result.json`
page objects**: `ocr_engine_client.py:145` does `{**page, ...}`, so anything extra leaks
into `latest_ocr_json`.

### The real limit: fusion, not segmentation
Measured on a real page (477 words): **78.6% projection, 9.0% hybrid**, 2573/2573 expected
characters, 0 contract violations. But `_distribute_tokens` spreads a block's tokens across
word boxes by width, so **12.4% of word boxes get empty text** (→ no characters at all) and
a symmetric **12.4% get two tokens** (→ phantom extra characters). Every merged token is one
stolen from a neighbour. Character accuracy is bounded above by fusion accuracy — improving
`_distribute_tokens` would lift all three levels at once, and is the highest-value next move.
The Gradio info panel reports both counters for exactly this reason.

## Known TODO / status
- **Phase 1 done & validated** end-to-end (submit→poll→download; searchable PDF; correct
  contract; multi-page merge).
- **Phase 2 — fusion quality:** current fusion (`app/fusion.py`) does a reading-order zip and
  spills surplus tokens onto the last box when docTR finds fewer word boxes than dots.ocr has
  tokens (visible as run-together words in dense blocks). Still searchable, but per-word box
  alignment needs a **Needleman-Wunsch** token↔box alignment fallback.
- **Prod hardening:** systemd (see `deploy/`), real `OCR_API_KEYS`, bind `0.0.0.0` + `ufw
  allow in on tailscale0 to any port 8080` so only tailnet peers reach it.

## Related
- Recognition engine + earlier design context: `~/dots.ocr` (dots.ocr demo/parser).
- The consumer & integration target: `~/vezilka-data-platform` (Django). The word-JSON
  contract and the `ocr_page_batch` seam are documented there; this engine's output is built
  to match it exactly.
