import { FormEvent, useCallback, useEffect, useState } from "react";
import type { SupervisorApiClient } from "../api/client";
import type {
  KnowledgeCategory,
  KnowledgeDocumentItem,
  KnowledgeQueryTestResult,
  KnowledgeSubsystemStatus,
} from "../types/supervisor";
import { formatTimestampLabel } from "../utils/formatters";
import { AlertBanner, EmptyState, SkeletonPanel, StatusBadge } from "./ui/UiPrimitives";

interface KnowledgePanelProps {
  api: SupervisorApiClient;
  onNotify: (tone: "ok" | "warn" | "danger", message: string) => void;
}

const CATEGORIES: readonly KnowledgeCategory[] = [
  "VISITING_HOURS",
  "PREPARATION",
  "INSURANCE",
  "DIRECTIONS",
  "BILLING_POLICY",
  "GENERAL",
];

function docStatusTone(status: string): "ok" | "warn" | "danger" | "neutral" {
  if (status === "APPROVED") return "ok";
  if (status === "PENDING_APPROVAL" || status === "UPLOADED") return "warn";
  if (status === "REJECTED") return "danger";
  return "neutral";
}

export function KnowledgePanel({ api, onNotify }: KnowledgePanelProps) {
  const [status, setStatus] = useState<KnowledgeSubsystemStatus | null>(null);
  const [docs, setDocs] = useState<KnowledgeDocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<KnowledgeCategory>("GENERAL");
  const [language, setLanguage] = useState("en");
  const [content, setContent] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [queryText, setQueryText] = useState("");
  const [queryLoading, setQueryLoading] = useState(false);
  const [queryResult, setQueryResult] = useState<KnowledgeQueryTestResult | null>(null);

  const loadKnowledge = useCallback(async () => {
    if (!api.fetchKnowledgeStatus || !api.fetchKnowledgeDocuments) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [s, d] = await Promise.all([
        api.fetchKnowledgeStatus(),
        api.fetchKnowledgeDocuments(),
      ]);
      setStatus(s);
      setDocs(d);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load knowledge subsystem.");
    } finally {
      setLoading(false);
    }
  }, [api]);

  useEffect(() => {
    void loadKnowledge();
  }, [loadKnowledge]);

  async function handleIngest(e: FormEvent) {
    e.preventDefault();
    if (!api.ingestKnowledgeDocument) return;
    setSubmitting(true);
    try {
      await api.ingestKnowledgeDocument({
        title: title.trim(),
        category,
        language,
        content,
        sourceFormat: "md",
        submitForApproval: true,
      });
      setTitle("");
      setContent("");
      onNotify("ok", "Document ingested & queued for supervisor approval.");
      await loadKnowledge();
    } catch (err: unknown) {
      onNotify("danger", err instanceof Error ? err.message : "Ingestion failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReview(docId: string, action: "APPROVE" | "REJECT" | "ARCHIVE") {
    if (!api.reviewKnowledgeDocument) return;
    const reason = action === "REJECT" ? "Rejected by hospital supervisor" : undefined;
    try {
      await api.reviewKnowledgeDocument(docId, action, reason);
      onNotify("ok", `Document ${action.toLowerCase()}d.`);
      await loadKnowledge();
    } catch (err: unknown) {
      onNotify("danger", err instanceof Error ? err.message : "Review failed.");
    }
  }

  async function handleQueryTest(e: FormEvent) {
    e.preventDefault();
    if (!api.testKnowledgeQuery || queryText.trim().length < 2) return;
    setQueryLoading(true);
    try {
      const res = await api.testKnowledgeQuery({ query: queryText.trim(), language: "en" });
      setQueryResult(res);
    } catch (err: unknown) {
      onNotify("danger", err instanceof Error ? err.message : "Knowledge test query failed.");
    } finally {
      setQueryLoading(false);
    }
  }

  if (loading) {
    return <SkeletonPanel rows={4} label="Loading hospital knowledge base" />;
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {error && (
        <AlertBanner tone="danger" role="alert" title="Knowledge Error">
          {error}
        </AlertBanner>
      )}

      {status && (
        <section className="panel" aria-label="RAG Subsystem Status">
          <div className="panel-header">
            <div>
              <h2>RAG Subsystem Readiness</h2>
              <p className="panel-subtitle">
                Model: <code>{status.embeddingModel}</code> ({status.embeddingDimensions}-dim,{" "}
                {status.embeddingProvider}) · Chunks embedded: {status.embeddedChunksMatchingModel}/
                {status.totalChunks}
              </p>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <StatusBadge tone={status.embeddingsReady ? "ok" : "warn"}>
                {status.embeddingsReady ? "Embeddings Ready" : "Keyword Fallback Only"}
              </StatusBadge>
              <StatusBadge tone={status.pgvectorInstalled ? "ok" : "neutral"}>
                {status.pgvectorInstalled ? "pgvector Active" : "pgvector Unavailable"}
              </StatusBadge>
            </div>
          </div>
          <p className="field-hint">{status.pgvectorActivationHint}</p>
        </section>
      )}

      <div className="split-grid">
        <section className="panel" aria-label="Submit Policy Document">
          <h2>Ingest Policy Document (Markdown / Text)</h2>
          <p className="panel-subtitle">
            Uploaded content starts as <strong>PENDING_APPROVAL</strong> and cannot be retrieved until approved.
          </p>
          <form onSubmit={(e) => void handleIngest(e)} className="kb-form">
            <label className="kb-field">
              <span className="kb-field-label">Document Title</span>
              <input
                type="text"
                required
                minLength={3}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. MRI Metal & Pacemaker Safety Prep"
              />
            </label>
            <div className="kb-field-grid">
              <label className="kb-field">
                <span className="kb-field-label">Category</span>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value as KnowledgeCategory)}
                >
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>
              <label className="kb-field">
                <span className="kb-field-label">Language</span>
                <select value={language} onChange={(e) => setLanguage(e.target.value)}>
                  <option value="en">English (en)</option>
                  <option value="hi">Hindi (hi)</option>
                  <option value="kn">Kannada (kn)</option>
                </select>
              </label>
            </div>
            <label className="kb-field">
              <span className="kb-field-label">Policy Text (.md / .txt)</span>
              <textarea
                className="kb-textarea"
                rows={4}
                required
                value={content}
                onChange={(e) => setContent(e.target.value)}
                placeholder="# Section Heading&#10;Enter hospital-verified policy rules..."
              />
            </label>
            <div className="kb-form-actions">
              <button type="submit" className="btn btn-coral" disabled={submitting}>
                {submitting ? "Ingesting & Chunking..." : "Ingest for Supervisor Review"}
              </button>
            </div>
          </form>
        </section>

        <section className="panel" aria-label="Test Knowledge Retrieval">
          <h2>Test Approved Knowledge Query</h2>
          <p className="panel-subtitle">
            Queries strictly approved, tenant-scoped documents using hybrid keyword + vector retrieval.
          </p>
          <form onSubmit={(e) => void handleQueryTest(e)} className="kb-query-form">
            <input
              type="text"
              value={queryText}
              onChange={(e) => setQueryText(e.target.value)}
              placeholder="Ask e.g. ICU visiting hours or cashless insurance..."
            />
            <button type="submit" className="btn btn-coral" disabled={queryLoading}>
              {queryLoading ? "Searching..." : "Test Query"}
            </button>
          </form>
          {queryResult && (
            <div style={{ display: "grid", gap: 8 }}>
              <StatusBadge tone={queryResult.found ? "ok" : "warn"}>
                {queryResult.answerPolicy} ({queryResult.retrievalMode ?? "none"})
              </StatusBadge>
              {!queryResult.found && (
                <p className="field-hint">{queryResult.fallbackMessage}</p>
              )}
              {queryResult.snippets.map((snip) => (
                <div key={`${snip.documentId}-${snip.sectionHeading ?? ""}`} className="card-subtle" style={{ padding: 10 }}>
                  <strong>{snip.title}</strong>{" "}
                  <span>(conf {snip.confidence.toFixed(2)})</span>
                  <p style={{ margin: "4px 0 0" }}>{snip.content}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="panel" aria-label="Knowledge Documents Registry">
        <h2>Hospital Policy Documents ({docs.length})</h2>
        {docs.length === 0 ? (
          <EmptyState title="No knowledge documents found" description="Upload a policy document above to start." />
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Category</th>
                  <th>Status</th>
                  <th>Version / Chunks</th>
                  <th>Verified</th>
                  <th>Review Actions</th>
                </tr>
              </thead>
              <tbody>
                {docs.map((doc) => (
                  <tr key={doc.documentId}>
                    <td>
                      <strong>{doc.title}</strong>
                      {doc.promptInjectionWarnings.length > 0 && (
                        <div className="field-hint" style={{ color: "var(--danger)" }}>
                          Prompt-injection pattern flagged ({doc.promptInjectionWarnings.length})
                        </div>
                      )}
                    </td>
                    <td>{doc.category}</td>
                    <td>
                      <StatusBadge tone={docStatusTone(doc.status)}>{doc.status}</StatusBadge>
                    </td>
                    <td>
                      v{doc.version} · {doc.chunkCount} chunks ({doc.embeddedChunkCount} emb)
                    </td>
                    <td>{formatTimestampLabel(doc.lastVerifiedAt)}</td>
                    <td>
                      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                        {(doc.status === "PENDING_APPROVAL" || doc.status === "UPLOADED") && (
                          <>
                            <button
                              type="button"
                              className="btn btn-primary"
                              onClick={() => void handleReview(doc.documentId, "APPROVE")}
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleReview(doc.documentId, "REJECT")}
                            >
                              Reject
                            </button>
                          </>
                        )}
                        {doc.status === "APPROVED" && (
                          <button
                            type="button"
                            className="btn"
                            onClick={() => void handleReview(doc.documentId, "ARCHIVE")}
                          >
                            Archive
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
