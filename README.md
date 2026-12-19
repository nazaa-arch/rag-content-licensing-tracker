# RAG Content Licensing & Attribution Tracker

[![CI](https://github.com/nazaa-arch/rag-content-licensing-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/nazaa-arch/rag-content-licensing-tracker/actions/workflows/ci.yml) ![Update](https://img.shields.io/badge/label-update%20%7C%202026--12--19-2ea44f) ![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

**Attribution and copyright licensing tracker for journalistic and third-party sources in Retrieval-Augmented Generation (RAG) pipelines.**

Inspired by [AMSI's advocacy for mandatory AI licensing of journalistic works under Indonesia's Copyright Bill (RUU Hak Cipta)](https://www.hukumonline.com/berita/a/amsi-dorong-aturan-platform-ai-wajib-bayar-lisensi-karya-jurnalistik-dalam-ruu-hak-cipta-lt6b1a43915a36d/), this repository provides a zero-dependency Python core library, CLI, REST API server (built-in stdlib + optional FastAPI), and a Next.js TypeScript compliance dashboard to automatically record article provenance, enforce licensing/opt-out policies, generate source citations, and audit publisher royalty accruals.

## Key Features

- **Source & License Registry (`SourceRegistry`)**: Tracks canonical article URLs, normalized domains, publishers, authors, publication dates, license types (`amsi-commercial`, `syndication-partner`, `cc-by-4.0`, `cc-by-nc-4.0`, `cc-by-sa-4.0`, `public-domain`, `all-rights-reserved`, `tdm-opt-out`), and per-1,000-retrieval royalty rates (IDR).
- **Policy-Aware Chunk Ingestion (`ingest_article`)**: Splits articles into overlapping chunks, computes SHA-256 content hashes and token estimates, stamps provenance/licensing metadata onto every chunk, and blocks ingestion when a source opts out (`tdm-opt-out`) or violates commercial RAG rules.
- **Runtime Attribution & Filtering (`AttributionTracker`)**: Evaluates retrieved chunks against the active usage context (`commercial_rag`, `non_commercial_research`, `internal_summary`), deduplicates source citations, formats references (`markdown`, `apa`, `inline`), filters restricted/blocked chunks, and computes micro-royalties per cited answer.
- **Compliance & Royalty Auditing**: Produces structured JSON and Markdown audit reports broken down by publisher, citation volume, license mix, and accrued royalties.
- **REST API & Next.js Dashboard**: Includes a built-in HTTP server (`create_stdlib_server`), an optional FastAPI factory (`create_fastapi_app`), and a Next.js + TypeScript starter dashboard (`src/app/page.tsx`, `src/lib/licensing.ts`) mirroring the compliance engine.

## Architecture

```text
rag-content-licensing-tracker/
├── rag_licensing_tracker/
│   ├── __init__.py          # Public library exports
│   ├── __main__.py          # `python -m rag_licensing_tracker` entrypoint
│   ├── models.py            # Enums & dataclasses (SourceRecord, IngestedChunk, RetrievalTrace, ...)
│   ├── registry.py          # Source & chunk registry + JSON persistence
│   ├── ingestion.py         # Text chunking, SHA-256 fingerprinting, ingestion policy checks
│   ├── tracker.py           # Retrieval tracking, citation rendering, royalty audit reports
│   ├── server.py            # Zero-dependency HTTP server + optional FastAPI app factory
│   └── cli.py               # CLI commands: demo, register-source, ingest, track, audit, serve
├── src/
│   ├── lib/
│   │   ├── types.ts         # TypeScript domain models mirroring Python dataclasses
│   │   └── licensing.ts     # Compliance evaluator, citation formatter, royalty aggregator
│   └── app/
│       ├── layout.tsx       # App Router root layout
│       ├── globals.css      # Accessible responsive layout & table styles
│       └── page.tsx         # Interactive RAG Policy & Citation Simulator dashboard
├── tests/                   # Comprehensive Python unittest suite (zero external deps)
├── pyproject.toml
├── package.json
├── tsconfig.json
└── LICENSE
```

## Installation

### Python Core (Zero Dependencies)

Requires **Python 3.11+**. No third-party packages are required to run the core library, CLI, built-in HTTP server, or tests.

```bash
git clone <repo-url>
cd rag-content-licensing-tracker
python -m unittest discover -s tests -v
```

Optional FastAPI mode:

```bash
pip install -r requirements.txt
```

### Next.js Dashboard (Optional)

Requires **Node.js 18+**:

```bash
npm install
npm run dev
```

## Concrete Usage Examples

### 1. Run the End-to-End Demo CLI

```bash
python -m rag_licensing_tracker demo
```

This seeds sample journalistic sources (AMSI commercial license, syndication partner, and a `tdm-opt-out` article), executes a retrieval trace, filters out the opted-out source, and prints the attributed answer plus a Markdown royalty audit table.

### 2. Stateful CLI Workflow

```bash
# Register a licensed journalistic source
python -m rag_licensing_tracker --state tracker_state.json register-source \
  --title "Aturan Platform AI Wajib Bayar Lisensi Karya Jurnalistik" \
  --url "https://www.hukumonline.com/berita/a/amsi-dorong-aturan-platform-ai-wajib-bayar-lisensi-karya-jurnalistik-dalam-ruu-hak-cipta-lt6b1a43915a36d/" \
  --publisher "Hukumonline" \
  --authors "Tim Redaksi" \
  --published-at "2026-04-15" \
  --license amsi-commercial \
  --royalty-per-1k 15000

# Ingest article text (note the returned source_id and chunk_id)
python -m rag_licensing_tracker --state tracker_state.json ingest \
  --source-id src_0c123456789a \
  --text "AMSI mengusulkan kewajiban lisensi dan pencatatan atribusi otomatis untuk RAG."

# Track a retrieval event and emit citations
python -m rag_licensing_tracker --state tracker_state.json track \
  --query "Apa usulan AMSI terkait lisensi AI?" \
  --chunks src_0c123456789a_chk_0000_abcd1234

# Export compliance & royalty audit report
python -m rag_licensing_tracker --state tracker_state.json audit --format markdown
```

### 3. Python Library Usage

```python
from rag_licensing_tracker import (
    AttributionTracker,
    LicenseType,
    RetrievedChunkInput,
    UsageContext,
    ingest_article,
)

tracker = AttributionTracker()
source = tracker.registry.register_source(
    title="Model Bagi Hasil Konten Berita di Ekosistem AI",
    url="https://example-news.id/ekonomi/bagi-hasil-ai",
    publisher="Media Ekonomi Nusantara",
    authors=["Rina Hartati"],
    published_at="2026-05-02",
    license_type=LicenseType.AMSI_COMMERCIAL_LICENSE,
    royalty_per_1k_retrievals_idr=15000.0,
)

chunks = ingest_article(
    tracker.registry,
    source.source_id,
    "Penerbit menerima kompensasi proporsional setiap kali artikelnya dirujuk oleh RAG komersial.",
)

trace = tracker.track_retrieval(
    query="Bagaimana skema kompensasi penerbit berita di AI?",
    retrieved_chunks=[RetrievedChunkInput(chunk_id=chunks[0].chunk_id, similarity_score=0.93)],
    usage_context=UsageContext.COMMERCIAL_RAG,
)

print(tracker.render_attributed_answer("Penerbit menerima royalti berbasis sitasi RAG.", trace))
print(tracker.generate_audit_report())
```

### 4. Start the HTTP API Server

Built-in zero-dependency HTTP server:

```bash
python -m rag_licensing_tracker serve --host 127.0.0.1 --port 8000
```

Or with FastAPI + Uvicorn (when optional dependencies are installed):

```python
from rag_licensing_tracker.server import create_fastapi_app

app = create_fastapi_app()
```

Endpoints:
- `GET /health`
- `GET /api/sources`, `POST /api/sources`
- `POST /api/ingest`
- `POST /api/track`
- `GET /api/traces`
- `GET /api/audit`

## License

MIT License — see [LICENSE](LICENSE).
