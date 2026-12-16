"""Unit tests for SourceRegistry and data model serialization."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from rag_licensing_tracker.models import LicenseType
from rag_licensing_tracker.registry import SourceRegistry, build_source_id, extract_domain


class TestSourceRegistry(unittest.TestCase):
    def test_extract_domain_normalizes_www(self) -> None:
        self.assertEqual(extract_domain("https://www.HukumOnline.com/berita/123"), "hukumonline.com")
        self.assertEqual(extract_domain("http://tempo.co/artikel"), "tempo.co")

    def test_extract_domain_rejects_invalid_url(self) -> None:
        with self.assertRaises(ValueError):
            extract_domain("ftp://example.com/file")
        with self.assertRaises(ValueError):
            extract_domain("not-a-url")

    def test_register_source_and_opt_out_defaults(self) -> None:
        registry = SourceRegistry()
        src = registry.register_source(
            title="Berita Eksklusif",
            url="https://www.example.id/berita/1",
            publisher="Media Contoh",
            authors=["Ayu", "Budi"],
            license_type=LicenseType.TDM_OPT_OUT,
            allow_rag_inference=True,
        )
        self.assertEqual(src.source_id, build_source_id("https://www.example.id/berita/1"))
        self.assertEqual(src.domain, "example.id")
        self.assertFalse(src.allow_rag_inference)

    def test_register_source_validation(self) -> None:
        registry = SourceRegistry()
        with self.assertRaises(ValueError):
            registry.register_source(title="   ", url="https://a.com/1", publisher="Pub")
        with self.assertRaises(ValueError):
            registry.register_source(title="Title", url="https://a.com/1", publisher="  ")
        with self.assertRaises(ValueError):
            registry.register_source(
                title="Title",
                url="https://a.com/1",
                publisher="Pub",
                royalty_per_1k_retrievals_idr=-10.0,
            )

    def test_update_license_and_filtering(self) -> None:
        registry = SourceRegistry()
        s1 = registry.register_source(
            title="Artikel Satu",
            url="https://news-a.id/1",
            publisher="Redaksi Satu",
            license_type=LicenseType.AMSI_COMMERCIAL_LICENSE,
            royalty_per_1k_retrievals_idr=10000,
        )
        registry.register_source(
            title="Artikel Dua",
            url="https://news-b.id/2",
            publisher="Redaksi Dua",
            license_type=LicenseType.CC_BY,
        )

        self.assertEqual(len(registry.list_sources(publisher="satu")), 1)
        self.assertEqual(len(registry.list_sources(license_type=LicenseType.CC_BY)), 1)

        updated = registry.update_license(
            s1.source_id,
            license_type=LicenseType.TDM_OPT_OUT,
            royalty_per_1k_retrievals_idr=0.0,
        )
        self.assertFalse(updated.allow_rag_inference)
        self.assertEqual(updated.royalty_per_1k_retrievals_idr, 0.0)

    def test_save_and_load_json_roundtrip(self) -> None:
        registry = SourceRegistry()
        src = registry.register_source(
            title="RUU Hak Cipta dan AI",
            url="https://hukumonline.com/ruu-hak-cipta",
            publisher="Hukumonline",
            authors=["Redaksi"],
            license_type=LicenseType.AMSI_COMMERCIAL_LICENSE,
            royalty_per_1k_retrievals_idr=15000.0,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "registry.json"
            registry.save_json(path)
            loaded = SourceRegistry.load_json(path)

        restored = loaded.get_source(src.source_id)
        self.assertEqual(restored.title, src.title)
        self.assertEqual(restored.license_type, LicenseType.AMSI_COMMERCIAL_LICENSE)
        self.assertEqual(restored.royalty_per_1k_retrievals_idr, 15000.0)
        self.assertIsNotNone(loaded.find_by_url("https://hukumonline.com/ruu-hak-cipta"))


if __name__ == "__main__":
    unittest.main()
