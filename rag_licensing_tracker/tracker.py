"""Attribution tracking, license compliance checks, citation formatting, and royalty auditing."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from .ingestion import LicensingPolicyError
from .models import (
    AttributionCitation,
    ComplianceStatus,
    LicenseType,
    PublisherRoyaltySummary,
    RetrievalTrace,
    RetrievedChunkInput,
    SourceRecord,
    UsageContext,
    utc_now_iso,
)
from .registry import SourceRegistry

__all__ = [
    "AttributionTracker",
    "LicensingPolicyError",
    "evaluate_usage_compliance",
    "format_citation",
]


def evaluate_usage_compliance(
    source: SourceRecord,
    usage_context: UsageContext,
) -> tuple[ComplianceStatus, list[str]]:
    """Determine compliance status and policy notes for citing a source in a given context."""
    warnings: list[str] = []

    if source.license_type == LicenseType.TDM_OPT_OUT or not source.allow_rag_inference:
        return (
            ComplianceStatus.BLOCKED,
            [f"Source '{source.title}' ({source.publisher}) opted out of RAG/AI inference."],
        )

    if (
        source.license_type == LicenseType.ALL_RIGHTS_RESERVED
        and usage_context == UsageContext.COMMERCIAL_RAG
    ):
        return (
            ComplianceStatus.BLOCKED,
            [
                f"Source '{source.title}' is All Rights Reserved; commercial RAG requires a publisher license."
            ],
        )

    if (
        source.license_type == LicenseType.CC_BY_NC
        and usage_context == UsageContext.COMMERCIAL_RAG
    ):
        return (
            ComplianceStatus.RESTRICTED,
            [
                f"Source '{source.title}' is licensed CC-BY-NC 4.0 and restricted from commercial RAG."
            ],
        )

    if source.license_type == LicenseType.CC_BY_SA:
        warnings.append(
            f"Source '{source.title}' uses CC-BY-SA 4.0; derivative outputs may require ShareAlike terms."
        )

    if not source.authors:
        warnings.append(
            f"Source '{source.title}' ({source.publisher}) is missing author metadata; citing publisher only."
        )

    if source.require_attribution:
        return ComplianceStatus.ATTRIBUTION_REQUIRED, warnings
    return ComplianceStatus.COMPLIANT, warnings


def format_citation(source: SourceRecord, index: int, style: str = "markdown") -> str:
    """Format a source attribution line in markdown, APA-like, or inline style."""
    authors_str = ", ".join(source.authors) if source.authors else source.publisher
    date_part = f" ({source.published_at[:10]})" if source.published_at else ""
    license_label = source.license_type.value

    normalized = style.strip().lower()
    if normalized == "apa":
        return f"[{index}] {authors_str}{date_part}. {source.title}. {source.publisher}. {source.url} [License: {license_label}]"
    if normalized == "inline":
        return f"[{index}] {source.publisher} — {source.title} ({license_label}): {source.url}"
    if normalized == "markdown":
        return (
            f"[{index}] [{source.title}]({source.url}) — "
            f"{authors_str}, *{source.publisher}*{date_part} (`{license_label}`)"
        )
    raise ValueError(f"Unsupported citation style: {style!r}")


class AttributionTracker:
    """Tracks RAG retrieval events, enforces licensing policies, and audits royalties."""

    def __init__(self, registry: SourceRegistry | None = None) -> None:
        self.registry: SourceRegistry = registry if registry is not None else SourceRegistry()
        self.traces: list[RetrievalTrace] = []

    def track_retrieval(
        self,
        *,
        query: str,
        retrieved_chunks: Iterable[RetrievedChunkInput | str],
        usage_context: UsageContext | str = UsageContext.COMMERCIAL_RAG,
        model_name: str = "rag-default",
        filter_blocked: bool = True,
        citation_style: str = "markdown",
    ) -> RetrievalTrace:
        """Record a RAG retrieval event, enforce license rules, and build attributed citations."""
        clean_query = query.strip()
        if not clean_query:
            raise ValueError("Query cannot be empty.")

        resolved_context = (
            usage_context
            if isinstance(usage_context, UsageContext)
            else UsageContext(str(usage_context))
        )

        normalized_inputs: list[RetrievedChunkInput] = []
        for item in retrieved_chunks:
            if isinstance(item, str):
                normalized_inputs.append(RetrievedChunkInput(chunk_id=item))
            else:
                normalized_inputs.append(item)

        citations: list[AttributionCitation] = []
        blocked_chunks: list[dict[str, Any]] = []
        warnings: list[str] = []
        seen_sources: dict[str, int] = {}
        estimated_royalty_idr = 0.0
        compliant = True

        for item in normalized_inputs:
            chunk = self.registry.get_chunk(item.chunk_id)
            source = self.registry.get_source(chunk.source_id)
            status, item_warnings = evaluate_usage_compliance(source, resolved_context)
            warnings.extend(item_warnings)

            if status == ComplianceStatus.BLOCKED or (
                status == ComplianceStatus.RESTRICTED and filter_blocked
            ):
                compliant = False if not filter_blocked else compliant
                blocked_chunks.append(
                    {
                        "chunk_id": chunk.chunk_id,
                        "source_id": source.source_id,
                        "title": source.title,
                        "publisher": source.publisher,
                        "license_type": source.license_type.value,
                        "status": status.value,
                        "reason": item_warnings[0] if item_warnings else "Blocked by licensing policy.",
                    }
                )
                continue

            if status == ComplianceStatus.RESTRICTED:
                compliant = False

            if source.source_id in seen_sources:
                citation_number = seen_sources[source.source_id]
            else:
                citation_number = len(seen_sources) + 1
                seen_sources[source.source_id] = citation_number

                if item.used_in_answer and source.royalty_per_1k_retrievals_idr > 0:
                    estimated_royalty_idr += source.royalty_per_1k_retrievals_idr / 1000.0

                citations.append(
                    AttributionCitation(
                        citation_number=citation_number,
                        chunk_id=chunk.chunk_id,
                        source_id=source.source_id,
                        title=source.title,
                        publisher=source.publisher,
                        authors=list(source.authors),
                        url=source.url,
                        published_at=source.published_at,
                        license_type=source.license_type,
                        license_url=source.license_url,
                        similarity_score=round(float(item.similarity_score), 4),
                        compliance_status=status,
                        attribution_text=format_citation(source, citation_number, style=citation_style),
                    )
                )

        # Deduplicate warnings while preserving insertion order.
        unique_warnings = list(dict.fromkeys(warnings))
        if blocked_chunks and filter_blocked:
            unique_warnings.append(
                f"Filtered {len(blocked_chunks)} chunk(s) due to licensing/opt-out restrictions."
            )

        trace = RetrievalTrace(
            trace_id=f"trc_{uuid.uuid4().hex[:12]}",
            query=clean_query,
            usage_context=resolved_context,
            model_name=model_name.strip() or "rag-default",
            timestamp=utc_now_iso(),
            citations=citations,
            blocked_chunks=blocked_chunks,
            warnings=unique_warnings,
            compliant=compliant and len(citations) > 0,
            estimated_royalty_idr=round(estimated_royalty_idr, 4),
        )
        self.traces.append(trace)
        return trace

    def render_attributed_answer(
        self,
        answer_text: str,
        trace: RetrievalTrace,
        *,
        heading: str = "Sources & Licensing Attribution",
    ) -> str:
        """Append formatted licensing citations and policy warnings to an LLM answer."""
        lines = [answer_text.strip(), "", f"### {heading}"]
        if not trace.citations:
            lines.append("- No eligible licensed sources were cited for this response.")
        else:
            for citation in trace.citations:
                lines.append(f"- {citation.attribution_text}")
        if trace.blocked_chunks:
            lines.append("")
            lines.append(
                f"> Policy notice: {len(trace.blocked_chunks)} retrieved chunk(s) excluded due to copyright/opt-out rules."
            )
        return "\n".join(lines)

    def generate_audit_report(self, publisher: str | None = None) -> dict[str, Any]:
        """Aggregate compliance metrics, license distribution, and publisher royalty totals."""
        target_pub = publisher.strip().lower() if publisher else None
        publisher_stats: dict[str, dict[str, Any]] = defaultdict(
            lambda: {
                "source_ids": set(),
                "retrieval_count": 0,
                "estimated_royalty_idr": 0.0,
                "licenses": set(),
            }
        )
        license_breakdown: dict[str, int] = defaultdict(int)
        total_citations = 0
        total_blocked = 0
        compliant_traces = 0
        total_royalty_idr = 0.0

        for trace in self.traces:
            if trace.compliant:
                compliant_traces += 1
            total_blocked += len(trace.blocked_chunks)
            for cit in trace.citations:
                if target_pub and target_pub not in cit.publisher.lower():
                    continue
                total_citations += 1
                license_breakdown[cit.license_type.value] += 1
                source = self.registry.get_source(cit.source_id)
                royalty = source.royalty_per_1k_retrievals_idr / 1000.0
                total_royalty_idr += royalty

                bucket = publisher_stats[cit.publisher]
                bucket["source_ids"].add(cit.source_id)
                bucket["retrieval_count"] += 1
                bucket["estimated_royalty_idr"] += royalty
                bucket["licenses"].add(cit.license_type.value)

        publishers = [
            PublisherRoyaltySummary(
                publisher=pub,
                source_count=len(stats["source_ids"]),
                retrieval_count=int(stats["retrieval_count"]),
                estimated_royalty_idr=round(float(stats["estimated_royalty_idr"]), 4),
                licenses=sorted(stats["licenses"]),
            ).to_dict()
            for pub, stats in sorted(
                publisher_stats.items(),
                key=lambda item: (-item[1]["estimated_royalty_idr"], -item[1]["retrieval_count"], item[0]),
            )
        ]

        return {
            "generated_at": utc_now_iso(),
            "registered_sources": len(self.registry.list_sources(publisher=publisher)),
            "ingested_chunks": len(self.registry.list_chunks()),
            "total_traces": len(self.traces),
            "compliant_traces": compliant_traces,
            "total_citations": total_citations,
            "total_blocked_chunks": total_blocked,
            "total_estimated_royalty_idr": round(total_royalty_idr, 4),
            "license_breakdown": dict(sorted(license_breakdown.items())),
            "publishers": publishers,
        }

    def export_audit_markdown(self, publisher: str | None = None) -> str:
        """Render the compliance and royalty audit report as Markdown."""
        report = self.generate_audit_report(publisher=publisher)
        lines = [
            "# RAG Content Licensing & Attribution Audit Report",
            "",
            f"- Generated at: `{report['generated_at']}`",
            f"- Registered sources: **{report['registered_sources']}**",
            f"- Ingested chunks: **{report['ingested_chunks']}**",
            f"- Retrieval traces: **{report['total_traces']}** ({report['compliant_traces']} compliant)",
            f"- Total citations issued: **{report['total_citations']}**",
            f"- Blocked chunk attempts: **{report['total_blocked_chunks']}**",
            f"- Estimated royalty accrued: **Rp {report['total_estimated_royalty_idr']:,.2f}**",
            "",
            "## Publisher Breakdown",
            "",
            "| Publisher | Sources | Citations | Licenses | Estimated Royalty (IDR) |",
            "| --- | ---: | ---: | --- | ---: |",
        ]
        if not report["publishers"]:
            lines.append("| _No citations recorded_ | 0 | 0 | - | 0.00 |")
        else:
            for pub in report["publishers"]:
                lines.append(
                    f"| {pub['publisher']} | {pub['source_count']} | {pub['retrieval_count']} | "
                    f"{', '.join(pub['licenses'])} | {pub['estimated_royalty_idr']:,.2f} |"
                )
        return "\n".join(lines)

    def save_state(self, path: str | Path) -> Path:
        """Persist registry and retrieval traces together to a single JSON file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "registry": self.registry.to_dict(),
            "traces": [t.to_dict() for t in self.traces],
        }
        target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return target

    @classmethod
    def load_state(cls, path: str | Path) -> AttributionTracker:
        """Load registry and retrieval traces from a JSON state file."""
        target = Path(path)
        payload = json.loads(target.read_text(encoding="utf-8"))
        registry = SourceRegistry.from_dict(payload.get("registry", {}))
        tracker = cls(registry=registry)
        tracker.traces = [RetrievalTrace.from_dict(t) for t in payload.get("traces", [])]
        return tracker
