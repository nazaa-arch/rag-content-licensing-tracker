import type {
  AttributionCitation,
  BlockedSourceNotice,
  ComplianceStatus,
  PublisherRoyaltySummary,
  RetrievalTrace,
  SourceRecord,
  UsageContext,
} from "./types";

export const SAMPLE_SOURCES: SourceRecord[] = [
  {
    source_id: "src_hukumonline_amsi",
    title:
      "AMSI Dorong Aturan Platform AI Wajib Bayar Lisensi Karya Jurnalistik dalam RUU Hak Cipta",
    url: "https://www.hukumonline.com/berita/a/amsi-dorong-aturan-platform-ai-wajib-bayar-lisensi-karya-jurnalistik-dalam-ruu-hak-cipta-lt6b1a43915a36d/",
    domain: "hukumonline.com",
    publisher: "Hukumonline",
    authors: ["Tim Redaksi Hukumonline"],
    published_at: "2026-04-15",
    license_type: "amsi-commercial",
    license_url: "",
    royalty_per_1k_retrievals_idr: 15000,
    allow_ai_training: false,
    allow_rag_inference: true,
    require_attribution: true,
    language: "id",
    tags: ["amsi", "copyright", "ruu-hak-cipta"],
  },
  {
    source_id: "src_media_ekonomi",
    title: "Model Bagi Hasil Konten Berita di Ekosistem Mesin Penjawab AI",
    url: "https://example-news.id/ekonomi/model-bagi-hasil-ai-2026",
    domain: "example-news.id",
    publisher: "Media Ekonomi Nusantara",
    authors: ["Rina Hartati", "Bagus Prakoso"],
    published_at: "2026-05-02",
    license_type: "syndication-partner",
    license_url: "",
    royalty_per_1k_retrievals_idr: 12000,
    allow_ai_training: false,
    allow_rag_inference: true,
    require_attribution: true,
    language: "id",
    tags: ["syndication", "royalty"],
  },
  {
    source_id: "src_riset_pers",
    title: "Laporan Terbuka Tata Kelola Sitasi AI untuk Ruang Redaksi",
    url: "https://risetpers.org/laporan/tata-kelola-sitasi-ai",
    domain: "risetpers.org",
    publisher: "Pusat Riset Pers Terbuka",
    authors: ["Nadia Kusuma"],
    published_at: "2026-03-20",
    license_type: "cc-by-nc-4.0",
    license_url: "https://creativecommons.org/licenses/by-nc/4.0/",
    royalty_per_1k_retrievals_idr: 0,
    allow_ai_training: false,
    allow_rag_inference: true,
    require_attribution: true,
    language: "id",
    tags: ["research", "cc-by-nc"],
  },
  {
    source_id: "src_investigasi_optout",
    title: "Laporan Investigasi Eksklusif: Arus Dana Digital",
    url: "https://example-investigasi.id/laporan-eksklusif",
    domain: "example-investigasi.id",
    publisher: "Investigasi Independen",
    authors: ["Damar Wijaya"],
    published_at: "2026-05-10",
    license_type: "tdm-opt-out",
    license_url: "",
    royalty_per_1k_retrievals_idr: 0,
    allow_ai_training: false,
    allow_rag_inference: false,
    require_attribution: true,
    language: "id",
    tags: ["opt-out", "exclusive"],
  },
];

export function evaluateUsageCompliance(
  source: SourceRecord,
  context: UsageContext,
): { status: ComplianceStatus; warnings: string[] } {
  const warnings: string[] = [];

  if (source.license_type === "tdm-opt-out" || !source.allow_rag_inference) {
    return {
      status: "blocked",
      warnings: [
        `Source '${source.title}' (${source.publisher}) opted out of RAG/AI inference.`,
      ],
    };
  }

  if (
    source.license_type === "all-rights-reserved" &&
    context === "commercial_rag"
  ) {
    return {
      status: "blocked",
      warnings: [
        `Source '${source.title}' is All Rights Reserved; commercial RAG requires a publisher license.`,
      ],
    };
  }

  if (source.license_type === "cc-by-nc-4.0" && context === "commercial_rag") {
    return {
      status: "restricted",
      warnings: [
        `Source '${source.title}' is licensed CC-BY-NC 4.0 and restricted from commercial RAG.`,
      ],
    };
  }

  if (source.authors.length === 0) {
    warnings.push(
      `Source '${source.title}' is missing author metadata; citing publisher only.`,
    );
  }

  return {
    status: source.require_attribution ? "attribution-required" : "compliant",
    warnings,
  };
}

export function formatCitation(source: SourceRecord, index: number): string {
  const authors =
    source.authors.length > 0 ? source.authors.join(", ") : source.publisher;
  const datePart = source.published_at ? ` (${source.published_at})` : "";
  return `[${index}] ${source.title} — ${authors}, ${source.publisher}${datePart} [${source.license_type}]`;
}

export function simulateRetrievalTrace(
  query: string,
  sources: SourceRecord[],
  context: UsageContext,
  filterBlocked = true,
): RetrievalTrace {
  const citations: AttributionCitation[] = [];
  const blockedChunks: BlockedSourceNotice[] = [];
  const warnings: string[] = [];
  let royaltyIdr = 0;

  for (const src of sources) {
    const check = evaluateUsageCompliance(src, context);
    warnings.push(...check.warnings);

    if (
      check.status === "blocked" ||
      (check.status === "restricted" && filterBlocked)
    ) {
      blockedChunks.push({
        source_id: src.source_id,
        title: src.title,
        publisher: src.publisher,
        license_type: src.license_type,
        status: check.status,
        reason: check.warnings[0] ?? "Blocked by licensing policy.",
      });
      continue;
    }

    const index = citations.length + 1;
    royaltyIdr += src.royalty_per_1k_retrievals_idr / 1000;
    citations.push({
      citation_number: index,
      source_id: src.source_id,
      title: src.title,
      publisher: src.publisher,
      authors: src.authors,
      url: src.url,
      published_at: src.published_at,
      license_type: src.license_type,
      compliance_status: check.status,
      attribution_text: formatCitation(src, index),
    });
  }

  return {
    trace_id: `trc_${Math.random().toString(16).slice(2, 10)}`,
    query,
    usage_context: context,
    model_name: "rag-policy-guard-v1",
    timestamp: new Date().toISOString(),
    citations,
    blocked_chunks: blockedChunks,
    warnings: Array.from(new Set(warnings)),
    compliant: citations.length > 0 && (filterBlocked || blockedChunks.length === 0),
    estimated_royalty_idr: Number(royaltyIdr.toFixed(4)),
  };
}

export function computePublisherRoyalties(
  traces: RetrievalTrace[],
  sources: SourceRecord[],
): PublisherRoyaltySummary[] {
  const sourceById = new Map(sources.map((s) => [s.source_id, s]));
  const buckets = new Map<
    string,
    {
      sourceIds: Set<string>;
      retrievals: number;
      royaltyIdr: number;
      licenses: Set<SourceRecord["license_type"]>;
    }
  >();

  for (const trace of traces) {
    for (const cit of trace.citations) {
      const src = sourceById.get(cit.source_id);
      const rate = src ? src.royalty_per_1k_retrievals_idr / 1000 : 0;
      const existing = buckets.get(cit.publisher) ?? {
        sourceIds: new Set<string>(),
        retrievals: 0,
        royaltyIdr: 0,
        licenses: new Set<SourceRecord["license_type"]>(),
      };
      existing.sourceIds.add(cit.source_id);
      existing.retrievals += 1;
      existing.royaltyIdr += rate;
      existing.licenses.add(cit.license_type);
      buckets.set(cit.publisher, existing);
    }
  }

  return Array.from(buckets.entries())
    .map(([publisher, data]) => ({
      publisher,
      source_count: data.sourceIds.size,
      retrieval_count: data.retrievals,
      estimated_royalty_idr: Number(data.royaltyIdr.toFixed(4)),
      licenses: Array.from(data.licenses).sort(),
    }))
    .sort((a, b) => b.estimated_royalty_idr - a.estimated_royalty_idr);
}

export async function fetchApiAudit(apiBaseUrl: string) {
  const res = await fetch(`${apiBaseUrl.replace(/\/$/, "")}/api/audit`);
  if (!res.ok) {
    throw new Error(`Audit request failed with HTTP ${res.status}`);
  }
  return res.json();
}
