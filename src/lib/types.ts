export type LicenseType =
  | "amsi-commercial"
  | "syndication-partner"
  | "cc-by-4.0"
  | "cc-by-nc-4.0"
  | "cc-by-sa-4.0"
  | "public-domain"
  | "all-rights-reserved"
  | "tdm-opt-out";

export type ComplianceStatus =
  | "compliant"
  | "attribution-required"
  | "restricted"
  | "blocked";

export type UsageContext =
  | "commercial_rag"
  | "non_commercial_research"
  | "internal_summary";

export interface SourceRecord {
  source_id: string;
  title: string;
  url: string;
  domain: string;
  publisher: string;
  authors: string[];
  published_at: string;
  license_type: LicenseType;
  license_url: string;
  royalty_per_1k_retrievals_idr: number;
  allow_ai_training: boolean;
  allow_rag_inference: boolean;
  require_attribution: boolean;
  language: string;
  tags: string[];
}

export interface AttributionCitation {
  citation_number: number;
  source_id: string;
  title: string;
  publisher: string;
  authors: string[];
  url: string;
  published_at: string;
  license_type: LicenseType;
  compliance_status: ComplianceStatus;
  attribution_text: string;
}

export interface BlockedSourceNotice {
  source_id: string;
  title: string;
  publisher: string;
  license_type: LicenseType;
  status: ComplianceStatus;
  reason: string;
}

export interface RetrievalTrace {
  trace_id: string;
  query: string;
  usage_context: UsageContext;
  model_name: string;
  timestamp: string;
  citations: AttributionCitation[];
  blocked_chunks: BlockedSourceNotice[];
  warnings: string[];
  compliant: boolean;
  estimated_royalty_idr: number;
}

export interface PublisherRoyaltySummary {
  publisher: string;
  source_count: number;
  retrieval_count: number;
  estimated_royalty_idr: number;
  licenses: LicenseType[];
}
