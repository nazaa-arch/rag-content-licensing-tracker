"""Source and chunk registry with JSON persistence and validation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

from .models import IngestedChunk, LicenseType, SourceRecord


def extract_domain(url: str) -> str:
    """Extract normalized lowercase domain name from an HTTP(S) URL."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"Invalid HTTP(S) URL: {url!r}")
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def build_source_id(url: str) -> str:
    """Generate a deterministic short ID from a canonical source URL."""
    digest = hashlib.sha256(url.strip().encode("utf-8")).hexdigest()[:12]
    return f"src_{digest}"


class SourceRegistry:
    """In-memory and JSON-serializable registry of content sources and ingested chunks."""

    def __init__(self) -> None:
        self._sources: dict[str, SourceRecord] = {}
        self._chunks: dict[str, IngestedChunk] = {}

    def register_source(
        self,
        *,
        title: str,
        url: str,
        publisher: str,
        authors: Iterable[str] = (),
        published_at: str = "",
        license_type: LicenseType | str = LicenseType.AMSI_COMMERCIAL_LICENSE,
        license_url: str = "",
        royalty_per_1k_retrievals_idr: float = 0.0,
        allow_ai_training: bool = False,
        allow_rag_inference: bool = True,
        require_attribution: bool = True,
        language: str = "id",
        tags: Iterable[str] = (),
        source_id: str | None = None,
    ) -> SourceRecord:
        """Validate and register (or update) a content source record."""
        clean_title = title.strip()
        clean_publisher = publisher.strip()
        clean_url = url.strip()
        if not clean_title:
            raise ValueError("Source title cannot be empty.")
        if not clean_publisher:
            raise ValueError("Publisher name cannot be empty.")
        if royalty_per_1k_retrievals_idr < 0:
            raise ValueError("Royalty rate cannot be negative.")

        domain = extract_domain(clean_url)
        resolved_license = (
            license_type
            if isinstance(license_type, LicenseType)
            else LicenseType(str(license_type))
        )
        resolved_id = (source_id or "").strip() or build_source_id(clean_url)

        # TDM opt-out sources automatically disallow RAG inference unless explicitly overridden later.
        effective_rag_inference = (
            False
            if resolved_license == LicenseType.TDM_OPT_OUT
            else bool(allow_rag_inference)
        )

        record = SourceRecord(
            source_id=resolved_id,
            title=clean_title,
            url=clean_url,
            domain=domain,
            publisher=clean_publisher,
            authors=[a.strip() for a in authors if a and a.strip()],
            published_at=published_at.strip(),
            license_type=resolved_license,
            license_url=license_url.strip(),
            royalty_per_1k_retrievals_idr=float(royalty_per_1k_retrievals_idr),
            allow_ai_training=bool(allow_ai_training),
            allow_rag_inference=effective_rag_inference,
            require_attribution=bool(require_attribution),
            language=language.strip() or "id",
            tags=[t.strip() for t in tags if t and t.strip()],
        )
        self._sources[record.source_id] = record
        return record

    def update_license(
        self,
        source_id: str,
        *,
        license_type: LicenseType | str | None = None,
        allow_rag_inference: bool | None = None,
        allow_ai_training: bool | None = None,
        royalty_per_1k_retrievals_idr: float | None = None,
        require_attribution: bool | None = None,
    ) -> SourceRecord:
        """Update licensing flags and royalty rates on an existing source."""
        source = self.get_source(source_id)
        if license_type is not None:
            source.license_type = (
                license_type
                if isinstance(license_type, LicenseType)
                else LicenseType(str(license_type))
            )
        if allow_rag_inference is not None:
            source.allow_rag_inference = bool(allow_rag_inference)
        if source.license_type == LicenseType.TDM_OPT_OUT:
            source.allow_rag_inference = False
        if allow_ai_training is not None:
            source.allow_ai_training = bool(allow_ai_training)
        if royalty_per_1k_retrievals_idr is not None:
            if royalty_per_1k_retrievals_idr < 0:
                raise ValueError("Royalty rate cannot be negative.")
            source.royalty_per_1k_retrievals_idr = float(royalty_per_1k_retrievals_idr)
        if require_attribution is not None:
            source.require_attribution = bool(require_attribution)
        return source

    def get_source(self, source_id: str) -> SourceRecord:
        """Retrieve a source by ID or raise KeyError."""
        if source_id not in self._sources:
            raise KeyError(f"Unknown source_id: {source_id!r}")
        return self._sources[source_id]

    def find_by_url(self, url: str) -> SourceRecord | None:
        """Find a registered source by exact URL."""
        target = url.strip()
        for src in self._sources.values():
            if src.url == target:
                return src
        return None

    def list_sources(
        self,
        *,
        publisher: str | None = None,
        license_type: LicenseType | str | None = None,
    ) -> list[SourceRecord]:
        """List registered sources with optional publisher or license filtering."""
        target_pub = publisher.strip().lower() if publisher else None
        target_lic = (
            license_type.value
            if isinstance(license_type, LicenseType)
            else (str(license_type) if license_type else None)
        )
        results: list[SourceRecord] = []
        for src in self._sources.values():
            if target_pub and target_pub not in src.publisher.lower():
                continue
            if target_lic and src.license_type.value != target_lic:
                continue
            results.append(src)
        return results

    def add_chunk(self, chunk: IngestedChunk) -> IngestedChunk:
        """Store an ingested chunk linked to a registered source."""
        if chunk.source_id not in self._sources:
            raise KeyError(f"Cannot add chunk for unregistered source_id: {chunk.source_id!r}")
        self._chunks[chunk.chunk_id] = chunk
        return chunk

    def get_chunk(self, chunk_id: str) -> IngestedChunk:
        """Retrieve an ingested chunk by ID or raise KeyError."""
        if chunk_id not in self._chunks:
            raise KeyError(f"Unknown chunk_id: {chunk_id!r}")
        return self._chunks[chunk_id]

    def list_chunks(self, source_id: str | None = None) -> list[IngestedChunk]:
        """List ingested chunks, optionally filtered by source_id."""
        if source_id is None:
            return list(self._chunks.values())
        return [c for c in self._chunks.values() if c.source_id == source_id]

    def to_dict(self) -> dict[str, object]:
        """Serialize registry state to a dictionary."""
        return {
            "sources": [s.to_dict() for s in self._sources.values()],
            "chunks": [c.to_dict() for c in self._chunks.values()],
        }

    def save_json(self, path: str | Path) -> Path:
        """Persist sources and chunks to a JSON file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        return target

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> SourceRegistry:
        """Reconstruct a SourceRegistry from a serialized dictionary."""
        registry = cls()
        for raw_src in data.get("sources", []):  # type: ignore[union-attr]
            src = SourceRecord.from_dict(raw_src)  # type: ignore[arg-type]
            registry._sources[src.source_id] = src
        for raw_chunk in data.get("chunks", []):  # type: ignore[union-attr]
            chunk = IngestedChunk.from_dict(raw_chunk)  # type: ignore[arg-type]
            registry._chunks[chunk.chunk_id] = chunk
        return registry

    @classmethod
    def load_json(cls, path: str | Path) -> SourceRegistry:
        """Load registry state from a JSON file."""
        target = Path(path)
        payload = json.loads(target.read_text(encoding="utf-8"))
        return cls.from_dict(payload)
