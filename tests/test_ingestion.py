"""Unit tests for article chunking, hashing, and ingestion policy enforcement."""

from __future__ import annotations

import unittest

from rag_licensing_tracker.ingestion import (
    LicensingPolicyError,
    chunk_text,
    compute_sha256,
    estimate_tokens,
    evaluate_ingestion_eligibility,
    ingest_article,
)
from rag_licensing_tracker.models import LicenseType, UsageContext
from rag_licensing_tracker.registry import SourceRegistry


class TestIngestion(unittest.TestCase):
    def test_chunk_text_splitting_and_validation(self) -> None:
        with self.assertRaises(ValueError):
            chunk_text("abc", chunk_size=0)
        with self.assertRaises(ValueError):
            chunk_text("abc", chunk_size=100, overlap=100)

        self.assertEqual(chunk_text("   \n\t  "), [])

        long_text = " ".join(f"Kalimat nomor {i} membahas lisensi konten media." for i in range(40))
        chunks = chunk_text(long_text, chunk_size=220, overlap=30)
        self.assertGreater(len(chunks), 3)
        for piece in chunks:
            self.assertLessEqual(len(piece), 220)

    def test_hash_and_token_estimation(self) -> None:
        digest = compute_sha256("halo dunia")
        self.assertEqual(len(digest), 64)
        self.assertEqual(estimate_tokens("   "), 0)
        self.assertGreaterEqual(estimate_tokens("AMSI mendorong aturan lisensi AI"), 5)

    def test_eligibility_rules(self) -> None:
        registry = SourceRegistry()
        amsi = registry.register_source(
            title="AMSI",
            url="https://amsi.or.id/1",
            publisher="AMSI",
            license_type=LicenseType.AMSI_COMMERCIAL_LICENSE,
        )
        cc_nc = registry.register_source(
            title="Riset",
            url="https://riset.org/1",
            publisher="Riset",
            license_type=LicenseType.CC_BY_NC,
        )
        arr = registry.register_source(
            title="Berbayar",
            url="https://koran.id/1",
            publisher="Koran",
            license_type=LicenseType.ALL_RIGHTS_RESERVED,
        )

        self.assertTrue(evaluate_ingestion_eligibility(amsi, UsageContext.COMMERCIAL_RAG)[0])
        self.assertFalse(evaluate_ingestion_eligibility(cc_nc, UsageContext.COMMERCIAL_RAG)[0])
        self.assertTrue(evaluate_ingestion_eligibility(cc_nc, UsageContext.NON_COMMERCIAL_RESEARCH)[0])
        self.assertFalse(evaluate_ingestion_eligibility(arr, UsageContext.COMMERCIAL_RAG)[0])

    def test_ingest_article_stamps_metadata_and_blocks_opt_out(self) -> None:
        registry = SourceRegistry()
        allowed = registry.register_source(
            title="Aturan Royalti AI",
            url="https://hukumonline.com/royalti",
            publisher="Hukumonline",
            authors=["Sari"],
            license_type=LicenseType.AMSI_COMMERCIAL_LICENSE,
            royalty_per_1k_retrievals_idr=15000.0,
        )
        opt_out = registry.register_source(
            title="Artikel Tertutup",
            url="https://tertutup.id/1",
            publisher="Tertutup",
            license_type=LicenseType.TDM_OPT_OUT,
        )

        chunks = ingest_article(
            registry,
            allowed.source_id,
            "Paragraf pertama tentang hak cipta jurnalistik. Paragraf kedua tentang transparansi sumber.",
            chunk_size=60,
            overlap=10,
        )
        self.assertGreaterEqual(len(chunks), 2)
        self.assertEqual(chunks[0].metadata["publisher"], "Hukumonline")
        self.assertEqual(chunks[0].metadata["license_type"], "amsi-commercial")
        self.assertEqual(len(registry.list_chunks(allowed.source_id)), len(chunks))

        with self.assertRaises(LicensingPolicyError):
            ingest_article(registry, opt_out.source_id, "Konten yang menolak TDM.")


if __name__ == "__main__":
    unittest.main()
