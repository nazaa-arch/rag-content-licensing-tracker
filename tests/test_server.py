"""Unit tests for the zero-dependency HTTP API server."""

from __future__ import annotations

import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rag_licensing_tracker.server import create_stdlib_server
from rag_licensing_tracker.tracker import AttributionTracker


class TestStdlibServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tracker = AttributionTracker()
        self.server = create_stdlib_server(self.tracker, host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def _request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = Request(url, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_end_to_end_api_flow(self) -> None:
        code, health = self._request("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(health["status"], "ok")

        code, source = self._request(
            "POST",
            "/api/sources",
            {
                "source_id": "src_api_1",
                "title": "Aturan Lisensi AI",
                "url": "https://media.id/aturan-ai",
                "publisher": "Media ID",
                "authors": ["Nadia"],
                "license_type": "amsi-commercial",
                "royalty_per_1k_retrievals_idr": 10000.0,
            },
        )
        self.assertEqual(code, 201)
        self.assertEqual(source["source_id"], "src_api_1")

        code, ingested = self._request(
            "POST",
            "/api/ingest",
            {
                "source_id": "src_api_1",
                "content": "Penerbit pers memperoleh royalti setiap artikel dirujuk dalam RAG.",
            },
        )
        self.assertEqual(code, 201)
        chunk_id = ingested["chunks"][0]["chunk_id"]

        code, trace = self._request(
            "POST",
            "/api/track",
            {
                "query": "Bagaimana skema royalti penerbit?",
                "retrieved_chunks": [{"chunk_id": chunk_id, "similarity_score": 0.91}],
            },
        )
        self.assertEqual(code, 201)
        self.assertTrue(trace["compliant"])
        self.assertAlmostEqual(trace["estimated_royalty_idr"], 10.0, places=4)

        code, audit = self._request("GET", "/api/audit")
        self.assertEqual(code, 200)
        self.assertEqual(audit["total_citations"], 1)

    def test_policy_block_and_error_responses(self) -> None:
        self._request(
            "POST",
            "/api/sources",
            {
                "source_id": "src_opt",
                "title": "Opt Out",
                "url": "https://optout.id/a",
                "publisher": "OptOut Media",
                "license_type": "tdm-opt-out",
            },
        )
        code, err = self._request(
            "POST",
            "/api/ingest",
            {"source_id": "src_opt", "content": "Dilarang indeks"},
        )
        self.assertEqual(code, 403)
        self.assertIn("blocked", err["error"].lower())

        code, missing = self._request("GET", "/api/unknown")
        self.assertEqual(code, 404)
        self.assertIn("error", missing)


if __name__ == "__main__":
    unittest.main()
