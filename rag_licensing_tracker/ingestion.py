"""Article chunking, hashing, and licensing eligibility enforcement for RAG ingestion."""

from __future__ import annotations

import hashlib
import math
import re

from .models import IngestedChunk, LicenseType, SourceRecord, UsageContext
from .registry import SourceRegistry


class LicensingPolicyError(PermissionError):
    """Raised when content ingestion or retrieval violates source licensing terms."""


def compute_sha256(text: str) -> str:
    """Compute SHA-256 hex digest of normalized UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def estimate_tokens(text: str) -> int:
    """Estimate token count using a lightweight whitespace + subword heuristic."""
    words = [w for w in re.split(r"\s+", text.strip()) if w]
    if not words:
        return 0
    return max(len(words), math.ceil(len(text) / 4))


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """Split text into overlapping chunks without breaking words unnecessarily."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0.")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and strictly less than chunk_size.")

    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    length = len(cleaned)
    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            # Prefer breaking on sentence boundary or whitespace near the end of the window.
            boundary = max(cleaned.rfind(". ", start + chunk_size // 2, end), cleaned.rfind(" ", start + chunk_size // 2, end))
            if boundary > start:
                end = boundary + (1 if cleaned[boundary] == "." else 0)
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        next_start = max(start + 1, end - overlap)
        start = next_start
    return chunks


def evaluate_ingestion_eligibility(
    source: SourceRecord,
    usage_context: UsageContext = UsageContext.COMMERCIAL_RAG,
) -> tuple[bool, str]:
    """Check whether a source is eligible to be indexed for the target RAG context."""
    if source.license_type == LicenseType.TDM_OPT_OUT:
        return False, "Source has declared TDM/AI opt-out (tdm-opt-out)."
    if not source.allow_rag_inference:
        return False, "Source policy sets allow_rag_inference=False."
    if (
        source.license_type == LicenseType.ALL_RIGHTS_RESERVED
        and usage_context == UsageContext.COMMERCIAL_RAG
    ):
        return (
            False,
            "All-rights-reserved content requires a commercial licensing agreement (e.g., AMSI license) before commercial RAG indexing.",
        )
    if (
        source.license_type == LicenseType.CC_BY_NC
        and usage_context == UsageContext.COMMERCIAL_RAG
    ):
        return False, "CC-BY-NC content cannot be indexed for commercial RAG usage."
    return True, "Eligible for RAG indexing."


def ingest_article(
    registry: SourceRegistry,
    source_id: str,
    content: str,
    *,
    chunk_size: int = 500,
    overlap: int = 50,
    enforce_policy: bool = True,
    usage_context: UsageContext = UsageContext.COMMERCIAL_RAG,
) -> list[IngestedChunk]:
    """Chunk an article and stamp provenance + copyright metadata onto each chunk."""
    source = registry.get_source(source_id)
    eligible, reason = evaluate_ingestion_eligibility(source, usage_context=usage_context)
    if enforce_policy and not eligible:
        raise LicensingPolicyError(f"Ingestion blocked for {source_id}: {reason}")

    pieces = chunk_text(content, chunk_size=chunk_size, overlap=overlap)
    if not pieces:
        raise ValueError("Article content produced zero non-empty chunks.")

    ingested: list[IngestedChunk] = []
    for idx, piece in enumerate(pieces):
        digest = compute_sha256(piece)
        chunk_id = f"{source.source_id}_chk_{idx:04d}_{digest[:8]}"
        chunk = IngestedChunk(
            chunk_id=chunk_id,
            source_id=source.source_id,
            chunk_index=idx,
            text=piece,
            token_count=estimate_tokens(piece),
            char_count=len(piece),
            content_sha256=digest,
            metadata={
                "title": source.title,
                "url": source.url,
                "domain": source.domain,
                "publisher": source.publisher,
                "authors": list(source.authors),
                "published_at": source.published_at,
                "license_type": source.license_type.value,
                "license_url": source.license_url,
                "require_attribution": source.require_attribution,
                "allow_ai_training": source.allow_ai_training,
                "royalty_per_1k_retrievals_idr": source.royalty_per_1k_retrievals_idr,
            },
        )
        registry.add_chunk(chunk)
        ingested.append(chunk)
    return ingested
