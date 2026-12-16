"""Data models and enums for RAG content licensing and attribution tracking."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class LicenseType(str, Enum):
    """Supported content licensing classifications for journalistic and web sources."""

    AMSI_COMMERCIAL_LICENSE = "amsi-commercial"
    SYNDICATION_PARTNER = "syndication-partner"
    CC_BY = "cc-by-4.0"
    CC_BY_NC = "cc-by-nc-4.0"
    CC_BY_SA = "cc-by-sa-4.0"
    PUBLIC_DOMAIN = "public-domain"
    ALL_RIGHTS_RESERVED = "all-rights-reserved"
    TDM_OPT_OUT = "tdm-opt-out"


class ComplianceStatus(str, Enum):
    """Result of evaluating a source license against a RAG usage context."""

    COMPLIANT = "compliant"
    ATTRIBUTION_REQUIRED = "attribution-required"
    RESTRICTED = "restricted"
    BLOCKED = "blocked"


class UsageContext(str, Enum):
    """Execution context in which retrieved content is consumed."""

    COMMERCIAL_RAG = "commercial_rag"
    NON_COMMERCIAL_RESEARCH = "non_commercial_research"
    INTERNAL_SUMMARY = "internal_summary"


@dataclass(slots=True)
class SourceRecord:
    """Canonical metadata record for a journalistic article or third-party source."""

    source_id: str
    title: str
    url: str
    domain: str
    publisher: str
    authors: list[str] = field(default_factory=list)
    published_at: str = ""
    license_type: LicenseType = LicenseType.AMSI_COMMERCIAL_LICENSE
    license_url: str = ""
    royalty_per_1k_retrievals_idr: float = 0.0
    allow_ai_training: bool = False
    allow_rag_inference: bool = True
    require_attribution: bool = True
    language: str = "id"
    tags: list[str] = field(default_factory=list)
    registered_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        """Serialize source record to a JSON-compatible dictionary."""
        data = asdict(self)
        data["license_type"] = self.license_type.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SourceRecord:
        """Deserialize a source record from a dictionary."""
        return cls(
            source_id=str(data["source_id"]),
            title=str(data["title"]),
            url=str(data["url"]),
            domain=str(data.get("domain", "")),
            publisher=str(data["publisher"]),
            authors=[str(a) for a in data.get("authors", [])],
            published_at=str(data.get("published_at", "")),
            license_type=LicenseType(data.get("license_type", LicenseType.AMSI_COMMERCIAL_LICENSE.value)),
            license_url=str(data.get("license_url", "")),
            royalty_per_1k_retrievals_idr=float(data.get("royalty_per_1k_retrievals_idr", 0.0)),
            allow_ai_training=bool(data.get("allow_ai_training", False)),
            allow_rag_inference=bool(data.get("allow_rag_inference", True)),
            require_attribution=bool(data.get("require_attribution", True)),
            language=str(data.get("language", "id")),
            tags=[str(t) for t in data.get("tags", [])],
            registered_at=str(data.get("registered_at", utc_now_iso())),
        )


@dataclass(slots=True)
class IngestedChunk:
    """A text chunk stamped with immutable source provenance and license metadata."""

    chunk_id: str
    source_id: str
    chunk_index: int
    text: str
    token_count: int
    char_count: int
    content_sha256: str
    ingested_at: str = field(default_factory=utc_now_iso)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize chunk to a JSON-compatible dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IngestedChunk:
        """Deserialize chunk from a dictionary."""
        return cls(
            chunk_id=str(data["chunk_id"]),
            source_id=str(data["source_id"]),
            chunk_index=int(data["chunk_index"]),
            text=str(data["text"]),
            token_count=int(data["token_count"]),
            char_count=int(data["char_count"]),
            content_sha256=str(data["content_sha256"]),
            ingested_at=str(data.get("ingested_at", utc_now_iso())),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass(slots=True)
class RetrievedChunkInput:
    """Input describing a chunk surfaced by a vector/BM25 retriever."""

    chunk_id: str
    similarity_score: float = 1.0
    used_in_answer: bool = True


@dataclass(slots=True)
class AttributionCitation:
    """Resolved attribution entry linking a retrieved chunk back to its copyright owner."""

    citation_number: int
    chunk_id: str
    source_id: str
    title: str
    publisher: str
    authors: list[str]
    url: str
    published_at: str
    license_type: LicenseType
    license_url: str
    similarity_score: float
    compliance_status: ComplianceStatus
    attribution_text: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize citation to a JSON-compatible dictionary."""
        data = asdict(self)
        data["license_type"] = self.license_type.value
        data["compliance_status"] = self.compliance_status.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AttributionCitation:
        """Deserialize citation from a dictionary."""
        return cls(
            citation_number=int(data["citation_number"]),
            chunk_id=str(data["chunk_id"]),
            source_id=str(data["source_id"]),
            title=str(data["title"]),
            publisher=str(data["publisher"]),
            authors=[str(a) for a in data.get("authors", [])],
            url=str(data["url"]),
            published_at=str(data.get("published_at", "")),
            license_type=LicenseType(data["license_type"]),
            license_url=str(data.get("license_url", "")),
            similarity_score=float(data.get("similarity_score", 1.0)),
            compliance_status=ComplianceStatus(data["compliance_status"]),
            attribution_text=str(data["attribution_text"]),
        )


@dataclass(slots=True)
class RetrievalTrace:
    """Audit log entry for a single RAG query and its resolved source attributions."""

    trace_id: str
    query: str
    usage_context: UsageContext
    model_name: str
    timestamp: str
    citations: list[AttributionCitation] = field(default_factory=list)
    blocked_chunks: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    compliant: bool = True
    estimated_royalty_idr: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize retrieval trace to a JSON-compatible dictionary."""
        return {
            "trace_id": self.trace_id,
            "query": self.query,
            "usage_context": self.usage_context.value,
            "model_name": self.model_name,
            "timestamp": self.timestamp,
            "citations": [c.to_dict() for c in self.citations],
            "blocked_chunks": list(self.blocked_chunks),
            "warnings": list(self.warnings),
            "compliant": self.compliant,
            "estimated_royalty_idr": self.estimated_royalty_idr,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RetrievalTrace:
        """Deserialize retrieval trace from a dictionary."""
        return cls(
            trace_id=str(data["trace_id"]),
            query=str(data["query"]),
            usage_context=UsageContext(data.get("usage_context", UsageContext.COMMERCIAL_RAG.value)),
            model_name=str(data.get("model_name", "rag-default")),
            timestamp=str(data.get("timestamp", utc_now_iso())),
            citations=[AttributionCitation.from_dict(c) for c in data.get("citations", [])],
            blocked_chunks=list(data.get("blocked_chunks", [])),
            warnings=[str(w) for w in data.get("warnings", [])],
            compliant=bool(data.get("compliant", True)),
            estimated_royalty_idr=float(data.get("estimated_royalty_idr", 0.0)),
        )


@dataclass(slots=True)
class PublisherRoyaltySummary:
    """Aggregated citation volume and estimated royalty breakdown for one publisher."""

    publisher: str
    source_count: int
    retrieval_count: int
    estimated_royalty_idr: float
    licenses: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize publisher royalty summary to a JSON-compatible dictionary."""
        return asdict(self)
