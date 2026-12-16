"""HTTP API server (zero-dependency stdlib server + optional FastAPI app factory)."""

from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from .ingestion import LicensingPolicyError, ingest_article
from .models import RetrievedChunkInput, UsageContext
from .tracker import AttributionTracker


def _handle_register_source(tracker: AttributionTracker, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    source = tracker.registry.register_source(
        title=body["title"],
        url=body["url"],
        publisher=body["publisher"],
        authors=body.get("authors", []),
        published_at=body.get("published_at", ""),
        license_type=body.get("license_type", "amsi-commercial"),
        license_url=body.get("license_url", ""),
        royalty_per_1k_retrievals_idr=float(body.get("royalty_per_1k_retrievals_idr", 0.0)),
        allow_ai_training=bool(body.get("allow_ai_training", False)),
        allow_rag_inference=bool(body.get("allow_rag_inference", True)),
        require_attribution=bool(body.get("require_attribution", True)),
        language=body.get("language", "id"),
        tags=body.get("tags", []),
        source_id=body.get("source_id"),
    )
    return HTTPStatus.CREATED, source.to_dict()


def _handle_ingest(tracker: AttributionTracker, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    chunks = ingest_article(
        tracker.registry,
        source_id=body["source_id"],
        content=body["content"],
        chunk_size=int(body.get("chunk_size", 500)),
        overlap=int(body.get("overlap", 50)),
        enforce_policy=bool(body.get("enforce_policy", True)),
        usage_context=UsageContext(body.get("usage_context", UsageContext.COMMERCIAL_RAG.value)),
    )
    return HTTPStatus.CREATED, {"chunks": [c.to_dict() for c in chunks], "count": len(chunks)}


def _handle_track(tracker: AttributionTracker, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    raw_chunks = body.get("retrieved_chunks", [])
    inputs = [
        RetrievedChunkInput(
            chunk_id=item["chunk_id"],
            similarity_score=float(item.get("similarity_score", 1.0)),
            used_in_answer=bool(item.get("used_in_answer", True)),
        )
        if isinstance(item, dict)
        else str(item)
        for item in raw_chunks
    ]
    trace = tracker.track_retrieval(
        query=body["query"],
        retrieved_chunks=inputs,
        usage_context=body.get("usage_context", UsageContext.COMMERCIAL_RAG.value),
        model_name=body.get("model_name", "rag-default"),
        filter_blocked=bool(body.get("filter_blocked", True)),
        citation_style=body.get("citation_style", "markdown"),
    )
    return HTTPStatus.CREATED, trace.to_dict()


def build_stdlib_handler(tracker: AttributionTracker) -> type[BaseHTTPRequestHandler]:
    """Create a ThreadingHTTPServer request handler bound to an AttributionTracker instance."""

    class LicensingRequestHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object.")
            return data

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._send_json(HTTPStatus.NO_CONTENT, {})

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            if parsed.path == "/health":
                self._send_json(HTTPStatus.OK, {"status": "ok"})
            elif parsed.path == "/api/sources":
                publisher = qs.get("publisher", [None])[0]
                license_type = qs.get("license_type", [None])[0]
                sources = tracker.registry.list_sources(publisher=publisher, license_type=license_type)
                self._send_json(HTTPStatus.OK, {"sources": [s.to_dict() for s in sources]})
            elif parsed.path == "/api/traces":
                self._send_json(HTTPStatus.OK, {"traces": [t.to_dict() for t in tracker.traces]})
            elif parsed.path == "/api/audit":
                publisher = qs.get("publisher", [None])[0]
                self._send_json(HTTPStatus.OK, tracker.generate_audit_report(publisher=publisher))
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown route: {parsed.path}"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                body = self._read_json()
                if parsed.path == "/api/sources":
                    status, payload = _handle_register_source(tracker, body)
                elif parsed.path == "/api/ingest":
                    status, payload = _handle_ingest(tracker, body)
                elif parsed.path == "/api/track":
                    status, payload = _handle_track(tracker, body)
                else:
                    status, payload = HTTPStatus.NOT_FOUND, {"error": f"Unknown route: {parsed.path}"}
            except LicensingPolicyError as exc:
                status, payload = HTTPStatus.FORBIDDEN, {"error": str(exc)}
            except (KeyError, ValueError, json.JSONDecodeError) as exc:
                status, payload = HTTPStatus.BAD_REQUEST, {"error": str(exc)}
            self._send_json(status, payload)

    return LicensingRequestHandler


def create_stdlib_server(
    tracker: AttributionTracker | None = None,
    host: str = "127.0.0.1",
    port: int = 8000,
) -> ThreadingHTTPServer:
    """Instantiate a zero-dependency HTTP server for the attribution tracker."""
    active_tracker = tracker if tracker is not None else AttributionTracker()
    handler = build_stdlib_handler(active_tracker)
    return ThreadingHTTPServer((host, port), handler)


def create_fastapi_app(tracker: AttributionTracker | None = None) -> Any:
    """Build a FastAPI application when `fastapi` is installed in the environment."""
    try:
        from fastapi import FastAPI, HTTPException
        from fastapi.middleware.cors import CORSMiddleware
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise ImportError(
            "FastAPI is not installed. Run `pip install fastapi uvicorn` or use the built-in stdlib server."
        ) from exc

    active_tracker = tracker if tracker is not None else AttributionTracker()
    app = FastAPI(
        title="RAG Content Licensing & Attribution Tracker API",
        version="0.1.0",
        description="Tracks journalistic licenses, citations, and royalty metrics across RAG pipelines.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/sources")
    def list_sources(publisher: str | None = None, license_type: str | None = None) -> dict[str, Any]:
        return {
            "sources": [
                s.to_dict()
                for s in active_tracker.registry.list_sources(publisher=publisher, license_type=license_type)
            ]
        }

    @app.post("/api/sources", status_code=201)
    def register_source(body: dict[str, Any]) -> dict[str, Any]:
        try:
            _, payload = _handle_register_source(active_tracker, body)
            return payload
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/ingest", status_code=201)
    def ingest(body: dict[str, Any]) -> dict[str, Any]:
        try:
            _, payload = _handle_ingest(active_tracker, body)
            return payload
        except LicensingPolicyError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/track", status_code=201)
    def track(body: dict[str, Any]) -> dict[str, Any]:
        try:
            _, payload = _handle_track(active_tracker, body)
            return payload
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/traces")
    def list_traces() -> dict[str, Any]:
        return {"traces": [t.to_dict() for t in active_tracker.traces]}

    @app.get("/api/audit")
    def get_audit(publisher: str | None = None) -> dict[str, Any]:
        return active_tracker.generate_audit_report(publisher=publisher)

    return app
