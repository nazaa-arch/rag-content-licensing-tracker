"use client";

import { useMemo, useState } from "react";
import {
  computePublisherRoyalties,
  evaluateUsageCompliance,
  SAMPLE_SOURCES,
  simulateRetrievalTrace,
} from "../lib/licensing";
import type { RetrievalTrace, UsageContext } from "../lib/types";

export default function DashboardPage() {
  const [query, setQuery] = useState(
    "Bagaimana usulan AMSI soal lisensi karya jurnalistik untuk platform AI?",
  );
  const [usageContext, setUsageContext] =
    useState<UsageContext>("commercial_rag");
  const [filterBlocked, setFilterBlocked] = useState(true);
  const [traces, setTraces] = useState<RetrievalTrace[]>(() => [
    simulateRetrievalTrace(
      "Bagaimana usulan AMSI soal lisensi karya jurnalistik untuk platform AI?",
      SAMPLE_SOURCES,
      "commercial_rag",
      true,
    ),
  ]);

  const latestTrace = traces[0];

  const publisherSummaries = useMemo(
    () => computePublisherRoyalties(traces, SAMPLE_SOURCES),
    [traces],
  );

  const totalRoyaltyIdr = useMemo(
    () =>
      traces.reduce((acc, item) => acc + item.estimated_royalty_idr, 0),
    [traces],
  );

  function handleRunSimulation(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!query.trim()) {
      return;
    }
    const nextTrace = simulateRetrievalTrace(
      query.trim(),
      SAMPLE_SOURCES,
      usageContext,
      filterBlocked,
    );
    setTraces((prev) => [nextTrace, ...prev]);
  }

  return (
    <div className="page-shell">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <header className="site-header">
        <h1>RAG Content Licensing &amp; Attribution Tracker</h1>
        <p className="subtitle">
          Monitor journalistic copyright compliance, source citations, TDM
          opt-out enforcement, and publisher royalty accruals across RAG
          pipelines.
        </p>
      </header>

      <main id="main-content" tabIndex={-1}>
        <section aria-label="Audit overview metrics" className="metrics-grid">
          <div className="card metric-card">
            <p className="metric-label">Registered Sources</p>
            <p className="metric-value">{SAMPLE_SOURCES.length}</p>
          </div>
          <div className="card metric-card">
            <p className="metric-label">Tracked Queries</p>
            <p className="metric-value">{traces.length}</p>
          </div>
          <div className="card metric-card">
            <p className="metric-label">Active Citations (Latest)</p>
            <p className="metric-value">{latestTrace.citations.length}</p>
          </div>
          <div className="card metric-card">
            <p className="metric-label">Accrued Royalty (IDR)</p>
            <p className="metric-value">Rp {totalRoyaltyIdr.toFixed(2)}</p>
          </div>
        </section>

        <section className="card" aria-labelledby="simulator-heading">
          <h2 id="simulator-heading">RAG Policy &amp; Citation Simulator</h2>
          <form onSubmit={handleRunSimulation}>
            <div className="controls-row">
              <div className="field">
                <label htmlFor="rag-query">RAG User Query</label>
                <span id="rag-query-hint" className="field-hint">
                  Simulates retrieving all registered sources and applying
                  licensing filters.
                </span>
                <input
                  id="rag-query"
                  type="text"
                  aria-describedby="rag-query-hint"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  required
                />
              </div>

              <div className="field">
                <label htmlFor="usage-context">Usage Context</label>
                <span id="usage-context-hint" className="field-hint">
                  Controls commercial vs non-commercial policy enforcement.
                </span>
                <select
                  id="usage-context"
                  aria-describedby="usage-context-hint"
                  value={usageContext}
                  onChange={(e) =>
                    setUsageContext(e.target.value as UsageContext)
                  }
                >
                  <option value="commercial_rag">Commercial RAG</option>
                  <option value="non_commercial_research">
                    Non-Commercial Research
                  </option>
                  <option value="internal_summary">Internal Summary</option>
                </select>
              </div>
            </div>

            <div className="controls-row">
              <label htmlFor="filter-blocked">
                <input
                  id="filter-blocked"
                  type="checkbox"
                  checked={filterBlocked}
                  onChange={(e) => setFilterBlocked(e.target.checked)}
                />{" "}
                Automatically exclude blocked / restricted sources
              </label>

              <button type="submit" className="primary">
                Evaluate Retrieval Trace
              </button>
            </div>
          </form>

          <div aria-live="polite">
            <h3>Latest Trace Citations ({latestTrace.trace_id})</h3>
            {latestTrace.citations.length === 0 ? (
              <p>No eligible sources passed the active licensing policy.</p>
            ) : (
              <ol>
                {latestTrace.citations.map((cit) => (
                  <li key={cit.source_id}>
                    <a href={cit.url} target="_blank" rel="noreferrer">
                      {cit.title}
                    </a>{" "}
                    — {cit.publisher} (<code>{cit.license_type}</code>)
                  </li>
                ))}
              </ol>
            )}

            {latestTrace.blocked_chunks.length > 0 && (
              <>
                <h3>Blocked / Restricted Sources</h3>
                <ul>
                  {latestTrace.blocked_chunks.map((blocked) => (
                    <li key={blocked.source_id}>
                      <strong>{blocked.publisher}</strong> — {blocked.reason}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        </section>

        <section className="card" aria-labelledby="sources-heading">
          <h2 id="sources-heading">Registered Source Licenses</h2>
          <div
            tabIndex={0}
            role="region"
            aria-labelledby="sources-table-caption"
            className="table-wrapper"
          >
            <table>
              <caption id="sources-table-caption">
                Source licensing registry evaluated for {usageContext}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Article Title</th>
                  <th scope="col">Publisher</th>
                  <th scope="col">License</th>
                  <th scope="col">Royalty / 1k (IDR)</th>
                  <th scope="col">Policy Status</th>
                </tr>
              </thead>
              <tbody>
                {SAMPLE_SOURCES.map((source) => {
                  const check = evaluateUsageCompliance(source, usageContext);
                  const badgeClass =
                    check.status === "blocked"
                      ? "badge badge-blocked"
                      : check.status === "restricted"
                        ? "badge badge-warn"
                        : "badge badge-ok";
                  return (
                    <tr key={source.source_id}>
                      <th scope="row">
                        <a href={source.url} target="_blank" rel="noreferrer">
                          {source.title}
                        </a>
                      </th>
                      <td>{source.publisher}</td>
                      <td>
                        <code>{source.license_type}</code>
                      </td>
                      <td>
                        Rp{" "}
                        {source.royalty_per_1k_retrievals_idr.toLocaleString(
                          "en-US",
                        )}
                      </td>
                      <td>
                        <span className={badgeClass}>{check.status}</span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>

        <section className="card" aria-labelledby="royalty-heading">
          <h2 id="royalty-heading">Publisher Royalty Attribution Summary</h2>
          <ul>
            {publisherSummaries.map((pub) => (
              <li key={pub.publisher}>
                <strong>{pub.publisher}</strong>: {pub.retrieval_count}{" "}
                citation(s), estimated Rp{" "}
                {pub.estimated_royalty_idr.toFixed(2)} (
                {pub.licenses.join(", ")})
              </li>
            ))}
          </ul>
        </section>
      </main>
    </div>
  );
}
