"""Unit tests for the CLI entrypoint."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from rag_licensing_tracker.cli import main


class TestCLI(unittest.TestCase):
    def test_demo_command(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            exit_code = main(["demo"])
        output = buf.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Sources & Licensing Attribution", output)
        self.assertIn("Hukumonline", output)

    def test_stateful_workflow_register_ingest_track_audit(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            state = str(Path(tmpdir) / "state.json")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(
                    [
                        "--state",
                        state,
                        "register-source",
                        "--title",
                        "Kebijakan AI Nasional",
                        "--url",
                        "https://contoh.id/kebijakan-ai",
                        "--publisher",
                        "Contoh Media",
                        "--authors",
                        "Raka,Sinta",
                        "--license",
                        "amsi-commercial",
                        "--royalty-per-1k",
                        "12000",
                    ]
                )
            self.assertEqual(rc, 0)
            source_id = json.loads(buf.getvalue())["source_id"]

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(
                    [
                        "--state",
                        state,
                        "ingest",
                        "--source-id",
                        source_id,
                        "--text",
                        "Artikel membahas regulasi hak cipta dan atribusi AI.",
                    ]
                )
            self.assertEqual(rc, 0)
            chunk_id = json.loads(buf.getvalue())["ingested"][0]["chunk_id"]

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(
                    [
                        "--state",
                        state,
                        "track",
                        "--query",
                        "Apa isi kebijakan AI?",
                        "--chunks",
                        chunk_id,
                    ]
                )
            self.assertEqual(rc, 0)
            trace = json.loads(buf.getvalue())
            self.assertTrue(trace["compliant"])

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["--state", state, "audit", "--format", "json"])
            self.assertEqual(rc, 0)
            audit = json.loads(buf.getvalue())
            self.assertEqual(audit["total_citations"], 1)
            self.assertAlmostEqual(audit["total_estimated_royalty_idr"], 12.0, places=4)


if __name__ == "__main__":
    unittest.main()
