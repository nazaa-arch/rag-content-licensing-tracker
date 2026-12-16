"""Unit tests for AttributionTracker, citation formatting, and royalty audits."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from rag_licensing_tracker.ingestion import ingest_article
from rag_licensing_tracker.models import ComplianceStatus, LicenseType, RetrievedChunkInput, UsageContext
from rag_licensing_tracker.registry import SourceRegistry
from rag_licensing_tracker.tracker import AttributionTracker, evaluate_usage_compliance, format_citation


class TestAttributionTracker(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = SourceRegistry()
        self.s_amsi = self.registry.register_source(
            source_id="src_amsi",
            title="Lisensi Karya Jurnalistik untuk AI",
            url="https://hukumonline.com/berita/lisensi-ai",
            publisher="Hukumonline",
            authors=["Dewi Lestari"],
            published_at="2026-04-15",
            license_type=LicenseType.AMSI_COMMERCIAL_LICENSE,
            royalty_per_1k_retrievals_idr=20000.0,
        )
        self.s_cc_nc = self.registry.register_source(
            source_id="src_cc_nc",
            title="Kajian Kebijakan Pers Digital",
            url="https://jurnal.ac.id/kajian-pers",
            publisher="Pusat Kajian Pers",
            authors=[],
            published_at="2026-03-01",
            license_type=LicenseType.CC_BY_NC,
            royalty_per_1k_retrievals_idr=0.0,
        )
        self.s_optout = self.registry.register_source(
            source_id="src_optout",
            title="Eksklusif Non-AI",
            url="https://eksklusif.id/non-ai",
            publisher="Eksklusif Media",
            license_type=LicenseType.TDM_OPT_OUT,
        )

        self.c_amsi = ingest_article(
            self.registry,
            self.s_amsi.source_id,
            "Kalimat satu sangat panjang untuk memaksa pembuatan dua chunk terpisah. "
            "Kalimat dua membahas pembagian royalti dan kewajiban sitasi di pipeline RAG.",
            chunk_size=80,
            overlap=10,
        )
        self.c_cc_nc = ingest_article(
            self.registry,
            self.s_cc_nc.source_id,
            "Kajian non-komersial mengenai ekosistem media digital.",
            usage_context=UsageContext.NON_COMMERCIAL_RESEARCH,
        )
        self.c_optout = ingest_article(
            self.registry,
            self.s_optout.source_id,
            "Konten ini tidak boleh dipakai untuk RAG.",
            enforce_policy=False,
        )
        self.tracker = AttributionTracker(self.registry)

    def test_format_citations_and_compliance_evaluation(self) -> None:
        md = format_citation(self.s_amsi, 1, style="markdown")
        apa = format_citation(self.s_amsi, 1, style="apa")
        inline = format_citation(self.s_amsi, 1, style="inline")
        self.assertIn("[1] [Lisensi Karya Jurnalistik untuk AI]", md)
        self.assertIn("Dewi Lestari (2026-04-15)", apa)
        self.assertIn("Hukumonline — Lisensi Karya Jurnalistik untuk AI", inline)
        with self.assertRaises(ValueError):
            format_citation(self.s_amsi, 1, style="bibtex")

        status_nc, _ = evaluate_usage_compliance(self.s_cc_nc, UsageContext.COMMERCIAL_RAG)
        self.assertEqual(status_nc, ComplianceStatus.RESTRICTED)
        status_research, warnings = evaluate_usage_compliance(self.s_cc_nc, UsageContext.NON_COMMERCIAL_RESEARCH)
        self.assertEqual(status_research, ComplianceStatus.ATTRIBUTION_REQUIRED)
        self.assertTrue(any("missing author" in w.lower() for w in warnings))

    def test_track_retrieval_deduplicates_sources_filters_blocked_and_calculates_royalty(self) -> None:
        trace = self.tracker.track_retrieval(
            query="Apa usulan lisensi karya jurnalistik?",
            retrieved_chunks=[
                RetrievedChunkInput(chunk_id=self.c_amsi[0].chunk_id, similarity_score=0.95),
                RetrievedChunkInput(chunk_id=self.c_amsi[1].chunk_id, similarity_score=0.90),
                RetrievedChunkInput(chunk_id=self.c_optout[0].chunk_id, similarity_score=0.80),
                RetrievedChunkInput(chunk_id=self.c_cc_nc[0].chunk_id, similarity_score=0.75),
            ],
            usage_context=UsageContext.COMMERCIAL_RAG,
            filter_blocked=True,
        )

        self.assertTrue(trace.compliant)
        self.assertEqual(len(trace.citations), 1)
        self.assertEqual(trace.citations[0].source_id, self.s_amsi.source_id)
        self.assertEqual(len(trace.blocked_chunks), 2)
        self.assertAlmostEqual(trace.estimated_royalty_idr, 20.0, places=4)

        rendered = self.tracker.render_attributed_answer("Jawaban contoh.", trace)
        self.assertIn("Sources & Licensing Attribution", rendered)
        self.assertIn("excluded due to copyright/opt-out rules", rendered)

    def test_unused_in_answer_excludes_royalty_and_unfiltered_restricted_marks_noncompliant(self) -> None:
        trace = self.tracker.track_retrieval(
            query="Riset non-komersial dalam konteks komersial",
            retrieved_chunks=[
                RetrievedChunkInput(chunk_id=self.c_amsi[0].chunk_id, used_in_answer=False),
                RetrievedChunkInput(chunk_id=self.c_cc_nc[0].chunk_id, used_in_answer=True),
            ],
            usage_context=UsageContext.COMMERCIAL_RAG,
            filter_blocked=False,
        )
        self.assertFalse(trace.compliant)
        self.assertEqual(trace.estimated_royalty_idr, 0.0)

    def test_audit_report_and_state_persistence(self) -> None:
        self.tracker.track_retrieval(
            query="Pertanyaan satu",
            retrieved_chunks=[self.c_amsi[0].chunk_id, self.c_optout[0].chunk_id],
        )
        report = self.tracker.generate_audit_report()
        self.assertEqual(report["total_traces"], 1)
        self.assertEqual(report["total_citations"], 1)
        self.assertEqual(report["total_blocked_chunks"], 1)
        self.assertAlmostEqual(report["total_estimated_royalty_idr"], 20.0, places=4)
        self.assertEqual(report["publishers"][0]["publisher"], "Hukumonline")

        markdown = self.tracker.export_audit_markdown()
        self.assertIn("| Hukumonline | 1 | 1 | amsi-commercial | 20.00 |", markdown)

        with tempfile.TemporaryDirectory() as tmpdir:
            state_file = Path(tmpdir) / "state.json"
            self.tracker.save_state(state_file)
            restored = AttributionTracker.load_state(state_file)

        self.assertEqual(len(restored.traces), 1)
        self.assertEqual(restored.generate_audit_report()["total_citations"], 1)


if __name__ == "__main__":
    unittest.main()
