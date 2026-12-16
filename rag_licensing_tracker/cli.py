"""Command-line interface for RAG Content Licensing & Attribution Tracker."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .ingestion import ingest_article
from .models import LicenseType, RetrievedChunkInput, UsageContext
from .server import create_stdlib_server
from .tracker import AttributionTracker


def build_demo_tracker() -> tuple[AttributionTracker, dict[str, str]]:
    """Populate a sample tracker with Indonesian journalism & open-licensed sources."""
    tracker = AttributionTracker()

    s_hukum = tracker.registry.register_source(
        source_id="src_hukumonline_amsi",
        title="AMSI Dorong Aturan Platform AI Wajib Bayar Lisensi Karya Jurnalistik dalam RUU Hak Cipta",
        url="https://www.hukumonline.com/berita/a/amsi-dorong-aturan-platform-ai-wajib-bayar-lisensi-karya-jurnalistik-dalam-ruu-hak-cipta-lt6b1a43915a36d/",
        publisher="Hukumonline",
        authors=["Tim Redaksi Hukumonline"],
        published_at="2026-04-15",
        license_type=LicenseType.AMSI_COMMERCIAL_LICENSE,
        royalty_per_1k_retrievals_idr=15000.0,
        tags=["amsi", "copyright", "ai-licensing"],
    )
    s_tempo = tracker.registry.register_source(
        source_id="src_media_ekonomi",
        title="Model Bagi Hasil Konten Berita di Ekosistem Mesin Penjawab AI",
        url="https://example-news.id/ekonomi/model-bagi-hasil-ai-2026",
        publisher="Media Ekonomi Nusantara",
        authors=["Rina Hartati", "Bagus Prakoso"],
        published_at="2026-05-02",
        license_type=LicenseType.SYNDICATION_PARTNER,
        royalty_per_1k_retrievals_idr=12000.0,
        tags=["syndication", "journalism"],
    )
    s_optout = tracker.registry.register_source(
        source_id="src_investigasi_optout",
        title="Laporan Investigasi Eksklusif: Arus Dana Digital",
        url="https://example-investigasi.id/laporan-eksklusif",
        publisher="Investigasi Independen",
        authors=["Damar Wijaya"],
        published_at="2026-05-10",
        license_type=LicenseType.TDM_OPT_OUT,
        allow_rag_inference=False,
        royalty_per_1k_retrievals_idr=0.0,
        tags=["opt-out", "exclusive"],
    )

    c1 = ingest_article(
        tracker.registry,
        s_hukum.source_id,
        (
            "Asosiasi Media Siber Indonesia (AMSI) mengusulkan agar Rancangan Undang-Undang Hak Cipta "
            "mewajibkan platform AI dan pengembang model bahasa membayar lisensi atas penggunaan karya jurnalistik. "
            "Mekanisme ini mencakup pencatatan atribusi otomatis dan skema royalti yang adil bagi redaksi."
        ),
    )
    c2 = ingest_article(
        tracker.registry,
        s_tempo.source_id,
        (
            "Model bagi hasil berbasis sitasi RAG memungkinkan penerbit menerima kompensasi proporsional "
            "setiap kali paragraf artikel mereka diambil untuk menyusun jawaban AI komersial."
        ),
    )
    # Index opt-out source with enforce_policy=False to demonstrate runtime blocking during retrieval.
    c3 = ingest_article(
        tracker.registry,
        s_optout.source_id,
        "Konten investigasi ini menolak pemrosesan TDM dan penjawaban RAG otomatis.",
        enforce_policy=False,
    )

    chunk_map = {
        "hukum": c1[0].chunk_id,
        "ekonomi": c2[0].chunk_id,
        "optout": c3[0].chunk_id,
    }
    return tracker, chunk_map


def _load_or_init(state_path: str | None) -> AttributionTracker:
    if state_path and Path(state_path).exists():
        return AttributionTracker.load_state(state_path)
    return AttributionTracker()


def _save_if_needed(tracker: AttributionTracker, state_path: str | None) -> None:
    if state_path:
        tracker.save_state(state_path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rag-licensing-tracker",
        description="Track content licensing, citations, and publisher royalties in RAG pipelines.",
    )
    parser.add_argument(
        "--state",
        default=None,
        help="Optional JSON file path to persist sources, chunks, and retrieval traces.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="Run an end-to-end RAG attribution & licensing demo.")

    reg = sub.add_parser("register-source", help="Register a journalistic or web source.")
    reg.add_argument("--title", required=True)
    reg.add_argument("--url", required=True)
    reg.add_argument("--publisher", required=True)
    reg.add_argument("--authors", default="", help="Comma-separated author names.")
    reg.add_argument("--published-at", default="")
    reg.add_argument(
        "--license",
        default=LicenseType.AMSI_COMMERCIAL_LICENSE.value,
        choices=[lt.value for lt in LicenseType],
    )
    reg.add_argument("--royalty-per-1k", type=float, default=0.0)

    ing = sub.add_parser("ingest", help="Chunk and stamp licensing metadata for a registered source.")
    ing.add_argument("--source-id", required=True)
    ing.add_argument("--text", default=None)
    ing.add_argument("--file", default=None)
    ing.add_argument("--chunk-size", type=int, default=500)
    ing.add_argument("--overlap", type=int, default=50)

    trk = sub.add_parser("track", help="Track retrieved chunks and emit attributed citations.")
    trk.add_argument("--query", required=True)
    trk.add_argument("--chunks", required=True, help="Comma-separated chunk IDs.")
    trk.add_argument(
        "--context",
        default=UsageContext.COMMERCIAL_RAG.value,
        choices=[ctx.value for ctx in UsageContext],
    )
    trk.add_argument("--style", default="markdown", choices=["markdown", "apa", "inline"])

    aud = sub.add_parser("audit", help="Generate compliance and royalty audit report.")
    aud.add_argument("--format", default="json", choices=["json", "markdown"])
    aud.add_argument("--publisher", default=None)

    srv = sub.add_parser("serve", help="Start the local HTTP API server.")
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=8000)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "demo":
        tracker, chunk_map = build_demo_tracker()
        trace = tracker.track_retrieval(
            query="Bagaimana usulan AMSI terkait lisensi karya jurnalistik untuk platform AI?",
            retrieved_chunks=[
                RetrievedChunkInput(chunk_id=chunk_map["hukum"], similarity_score=0.94),
                RetrievedChunkInput(chunk_id=chunk_map["ekonomi"], similarity_score=0.88),
                RetrievedChunkInput(chunk_id=chunk_map["optout"], similarity_score=0.79),
            ],
            usage_context=UsageContext.COMMERCIAL_RAG,
            model_name="demo-rag-v1",
        )
        answer = (
            "AMSI mendorong pengaturan lisensi karya jurnalistik dalam RUU Hak Cipta agar platform AI "
            "memberikan atribusi sumber yang jelas dan skema bagi hasil yang adil bagi media."
        )
        print(tracker.render_attributed_answer(answer, trace))
        print("\n" + tracker.export_audit_markdown())
        return 0

    tracker = _load_or_init(args.state)

    if args.command == "register-source":
        authors = [a.strip() for a in args.authors.split(",") if a.strip()]
        record = tracker.registry.register_source(
            title=args.title,
            url=args.url,
            publisher=args.publisher,
            authors=authors,
            published_at=args.published_at,
            license_type=args.license,
            royalty_per_1k_retrievals_idr=args.royalty_per_1k,
        )
        _save_if_needed(tracker, args.state)
        print(json.dumps(record.to_dict(), indent=2, ensure_ascii=False))
        return 0

    if args.command == "ingest":
        content = args.text
        if args.file:
            content = Path(args.file).read_text(encoding="utf-8")
        if not content:
            parser.error("Provide either --text or --file for ingest.")
        chunks = ingest_article(
            tracker.registry,
            args.source_id,
            content,
            chunk_size=args.chunk_size,
            overlap=args.overlap,
        )
        _save_if_needed(tracker, args.state)
        print(json.dumps({"ingested": [c.to_dict() for c in chunks]}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "track":
        chunk_ids = [c.strip() for c in args.chunks.split(",") if c.strip()]
        trace = tracker.track_retrieval(
            query=args.query,
            retrieved_chunks=chunk_ids,
            usage_context=args.context,
            citation_style=args.style,
        )
        _save_if_needed(tracker, args.state)
        print(json.dumps(trace.to_dict(), indent=2, ensure_ascii=False))
        return 0

    if args.command == "audit":
        if args.format == "markdown":
            print(tracker.export_audit_markdown(publisher=args.publisher))
        else:
            print(json.dumps(tracker.generate_audit_report(publisher=args.publisher), indent=2, ensure_ascii=False))
        return 0

    if args.command == "serve":
        server = create_stdlib_server(tracker=tracker, host=args.host, port=args.port)
        print(f"Serving RAG Content Licensing Tracker API on http://{args.host}:{args.port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0

    return 1
