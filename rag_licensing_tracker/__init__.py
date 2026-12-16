"""Content Licensing & Attribution Tracker for RAG/AI pipelines."""

from .ingestion import (
    chunk_text,
    compute_sha256,
    estimate_tokens,
    evaluate_ingestion_eligibility,
    ingest_article,
)
from .models import (
    AttributionCitation,
    ComplianceStatus,
    IngestedChunk,
    LicenseType,
    PublisherRoyaltySummary,
    RetrievalTrace,
    RetrievedChunkInput,
    SourceRecord,
    UsageContext,
)
from .registry import SourceRegistry
from .tracker import (
    AttributionTracker,
    LicensingPolicyError,
    evaluate_usage_compliance,
    format_citation,
)

__all__ = [
    "AttributionCitation",
    "AttributionTracker",
    "ComplianceStatus",
    "IngestedChunk",
    "LicenseType",
    "LicensingPolicyError",
    "PublisherRoyaltySummary",
    "RetrievalTrace",
    "RetrievedChunkInput",
    "SourceRecord",
    "SourceRegistry",
    "UsageContext",
    "chunk_text",
    "compute_sha256",
    "estimate_tokens",
    "evaluate_ingestion_eligibility",
    "evaluate_usage_compliance",
    "format_citation",
    "ingest_article",
]

__version__ = "0.1.0"
