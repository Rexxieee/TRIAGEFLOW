"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  BookOpen,
  FileText,
  Loader2,
  PlusCircle,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useOps } from "@/components/OpsContext";
import { api, getErrorMessage } from "@/lib/api";
import { formatDateTime, formatPercent } from "@/lib/format";
import type { KBDocumentSummary, KBSearchResult } from "@/types/triage";

const SAMPLE_SOP_TITLE = "Okta MFA & Corporate Password Reset SOP";
const SAMPLE_SOP_CONTENT = `# Okta MFA & Corporate Password Reset SOP

## Scope
This standard operating procedure applies to employees who have upgraded their phone, lost access to Okta Verify MFA push notifications, or need to reset their corporate SSO password.

## Self-Service Password Reset
1. Navigate to the internal Okta portal at https://sso.internal.corp and click **Need help signing in? -> Forgot password**.
2. Complete identity verification via your secondary hardware security key (YubiKey) or registered backup email.
3. Choose a new passphrase of at least 14 characters; passwords cannot reuse any of your last 5 corporate credentials.

## Resetting Okta Verify MFA on a New Phone
1. If you still have your backup YubiKey or SMS factor, sign into **Okta Settings -> Security Methods -> Okta Verify -> Remove** and enroll the new device by scanning the QR code.
2. If you are completely locked out of all MFA factors, open the IT Self-Service Identity Portal or submit a support ticket with your employee ID and manager confirmation.
3. IT Support verifies identity via a 2-minute video call or manager Slack approval, issues a 15-minute temporary Okta Bypass Code, and triggers MFA factor reset.

## SLA & Escalation
Standard MFA and password resets are resolved immediately via self-service or within 15 minutes during business hours. Suspected account compromise must be escalated immediately to Security Ops as Critical priority.`;

export default function KnowledgeBasePage() {
  const { pushToast, refreshTick } = useOps();

  // Ingest form state
  const [docTitle, setDocTitle] = useState("");
  const [content, setContent] = useState("");
  const [ingesting, setIngesting] = useState(false);

  // Documents list state
  const [documents, setDocuments] = useState<KBDocumentSummary[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [docsError, setDocsError] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  // Live vector search state
  const [searchQuery, setSearchQuery] = useState("");
  const [threshold, setThreshold] = useState(0.7);
  const [searching, setSearching] = useState(false);
  const [searchRan, setSearchRan] = useState(false);
  const [searchResults, setSearchResults] = useState<KBSearchResult[]>([]);
  const [searchError, setSearchError] = useState<string | null>(null);

  const fetchDocuments = useCallback(async () => {
    try {
      const res = await api.listKBDocuments();
      setDocuments(res.documents);
      setDocsError(null);
    } catch (err) {
      setDocsError(getErrorMessage(err));
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const loadDocs = async () => {
      try {
        const res = await api.listKBDocuments();
        if (!active) return;
        setDocuments(res.documents);
        setDocsError(null);
      } catch (err) {
        if (active) {
          setDocsError(getErrorMessage(err));
        }
      } finally {
        if (active) {
          setLoadingDocs(false);
        }
      }
    };
    void loadDocs();
    return () => {
      active = false;
    };
  }, [refreshTick]);

  const handleLoadSample = () => {
    setDocTitle(SAMPLE_SOP_TITLE);
    setContent(SAMPLE_SOP_CONTENT);
  };

  const handleIngest = async (event: FormEvent) => {
    event.preventDefault();
    if (!docTitle.trim() || !content.trim()) {
      pushToast({
        title: "Missing document fields",
        description: "Provide both a document title and Markdown content.",
        variant: "warning",
      });
      return;
    }

    setIngesting(true);
    try {
      const result = await api.ingestKB({
        doc_title: docTitle.trim(),
        content: content.trim(),
        metadata: { source: "ops-console" },
      });
      setDocTitle("");
      setContent("");
      pushToast({
        title: "SOP indexed in pgvector",
        description: `"${result.doc_title}" split into ${result.chunk_count} chunk${
          result.chunk_count === 1 ? "" : "s"
        } and embedded (768 dims).`,
        variant: "success",
      });
      await fetchDocuments();
    } catch (err) {
      pushToast({
        title: "Ingestion failed",
        description: getErrorMessage(err),
        variant: "error",
      });
    } finally {
      setIngesting(false);
    }
  };

  const handleDelete = async (doc: KBDocumentSummary) => {
    setDeletingId(doc.doc_id);
    try {
      const res = await api.deleteKBDocument(doc.doc_id);
      setConfirmDeleteId(null);
      setDocuments((prev) => prev.filter((item) => item.doc_id !== doc.doc_id));
      pushToast({
        title: "Document deleted",
        description: `Removed "${doc.doc_title}" (${res.deleted_chunks} chunks).`,
        variant: "info",
      });
    } catch (err) {
      pushToast({
        title: "Delete failed",
        description: getErrorMessage(err),
        variant: "error",
      });
    } finally {
      setDeletingId(null);
    }
  };

  const handleSearch = async (event: FormEvent) => {
    event.preventDefault();
    if (!searchQuery.trim()) {
      return;
    }
    setSearching(true);
    setSearchError(null);
    try {
      const res = await api.searchKB({
        query: searchQuery.trim(),
        match_threshold: threshold,
        match_count: 5,
      });
      setSearchResults(res.results);
      setSearchRan(true);
    } catch (err) {
      setSearchError(getErrorMessage(err));
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Row: Ingest Form + Indexed Docs */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Ingest SOP Form */}
        <section className="rounded-xl border border-zinc-800 bg-[#111114] p-5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800/80 pb-3.5">
            <div>
              <h2 className="text-sm font-semibold text-zinc-100">
                Ingest Knowledge Base SOP
              </h2>
              <p className="text-xs text-zinc-500">
                Documents are chunked (~500 words, 80-word overlap) and embedded to 768-dim vectors.
              </p>
            </div>
            <button
              type="button"
              onClick={handleLoadSample}
              className="inline-flex items-center gap-1.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1.5 text-xs font-medium text-emerald-300 transition hover:bg-emerald-500/20"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>Load Sample IT SOP</span>
            </button>
          </div>

          <form onSubmit={handleIngest} className="mt-4 space-y-4">
            <div>
              <label
                htmlFor="kb-title"
                className="mb-1.5 block text-xs font-medium text-zinc-300"
              >
                Document Title
              </label>
              <input
                id="kb-title"
                type="text"
                required
                value={docTitle}
                onChange={(e) => setDocTitle(e.target.value)}
                placeholder="e.g., Okta MFA & Corporate Password Reset SOP"
                className="w-full rounded-md border border-zinc-800 bg-[#09090b] px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-zinc-600 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="kb-content"
                className="mb-1.5 block text-xs font-medium text-zinc-300"
              >
                Markdown Content
              </label>
              <textarea
                id="kb-content"
                required
                rows={10}
                value={content}
                onChange={(e) => setContent(e.target.value)}
                placeholder="# Procedure Title&#10;&#10;Paste Markdown runbooks, troubleshooting steps, or policy documentation..."
                className="w-full rounded-md border border-zinc-800 bg-[#09090b] px-3 py-2.5 font-mono text-xs leading-relaxed text-zinc-100 placeholder:text-zinc-600 focus:border-zinc-600 focus:outline-none"
              />
            </div>

            <div className="flex items-center justify-between gap-3">
              <span className="font-mono text-[11px] text-zinc-500">
                {content.trim()
                  ? `${content.trim().split(/\s+/).length} words`
                  : "0 words"}
              </span>
              <button
                type="submit"
                disabled={ingesting}
                className="inline-flex items-center gap-2 rounded-md bg-emerald-500 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {ingesting ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <PlusCircle className="h-3.5 w-3.5" />
                )}
                <span>Ingest & Embed Document</span>
              </button>
            </div>
          </form>
        </section>

        {/* Indexed Documents List */}
        <section className="flex flex-col rounded-xl border border-zinc-800 bg-[#111114] p-5 lg:col-span-5">
          <div className="flex items-center justify-between border-b border-zinc-800/80 pb-3.5">
            <div>
              <h2 className="text-sm font-semibold text-zinc-100">
                Indexed Documents
              </h2>
              <p className="text-xs text-zinc-500">
                Active SOP documents searchable by the RAG pipeline
              </p>
            </div>
            <span className="rounded-md border border-zinc-800 bg-zinc-950 px-2 py-0.5 font-mono text-xs text-zinc-300">
              {documents.length}
            </span>
          </div>

          {docsError && (
            <div className="mt-4 flex items-start gap-2 rounded-lg border border-rose-500/35 bg-rose-500/10 p-3 text-xs text-rose-300">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
              <span>{docsError}</span>
            </div>
          )}

          <div className="mt-4 flex-1 space-y-2.5 overflow-y-auto">
            {loadingDocs ? (
              <div className="flex items-center justify-center gap-2 py-12 text-xs text-zinc-400">
                <Loader2 className="h-4 w-4 animate-spin" />
                <span>Loading indexed documents...</span>
              </div>
            ) : documents.length === 0 ? (
              <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-zinc-800 py-12 text-center">
                <BookOpen className="h-5 w-5 text-zinc-600" />
                <p className="text-xs font-medium text-zinc-300">
                  Knowledge Base is empty
                </p>
                <p className="max-w-xs text-[11px] text-zinc-500">
                  Click &ldquo;Load Sample IT SOP&rdquo; on the left to ingest your first document.
                </p>
              </div>
            ) : (
              documents.map((doc) => {
                const confirming = confirmDeleteId === doc.doc_id;
                const deleting = deletingId === doc.doc_id;
                return (
                  <div
                    key={doc.doc_id}
                    className="rounded-lg border border-zinc-800/90 bg-zinc-950/60 p-3.5 transition hover:border-zinc-700"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex min-w-0 items-start gap-2.5">
                        <FileText className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400/80" />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-zinc-100">
                            {doc.doc_title}
                          </p>
                          <div className="mt-1 flex flex-wrap items-center gap-2 font-mono text-[11px] text-zinc-500">
                            <span className="rounded border border-zinc-800 bg-zinc-900 px-1.5 py-0.5 text-zinc-300">
                              {doc.chunk_count} chunk
                              {doc.chunk_count === 1 ? "" : "s"}
                            </span>
                            <span>{formatDateTime(doc.created_at)}</span>
                          </div>
                        </div>
                      </div>

                      {confirming ? (
                        <div className="flex shrink-0 items-center gap-1.5">
                          <button
                            type="button"
                            disabled={deleting}
                            onClick={() => void handleDelete(doc)}
                            className="rounded border border-rose-500/40 bg-rose-500/20 px-2 py-1 text-[11px] font-semibold text-rose-300 transition hover:bg-rose-500/30 disabled:opacity-60"
                          >
                            {deleting ? "..." : "Confirm"}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-[11px] text-zinc-400 hover:text-zinc-200"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(doc.doc_id)}
                          title="Delete document"
                          className="rounded p-1.5 text-zinc-500 transition hover:bg-rose-500/15 hover:text-rose-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </section>
      </div>

      {/* Live Vector Search Tester */}
      <section className="rounded-xl border border-zinc-800 bg-[#111114] p-5">
        <div className="border-b border-zinc-800/80 pb-3.5">
          <h2 className="text-sm font-semibold text-zinc-100">
            Live Vector Search Tester
          </h2>
          <p className="text-xs text-zinc-500">
            Test pgvector cosine similarity retrieval (`match_knowledge_chunks` RPC) against your indexed SOPs.
          </p>
        </div>

        <form
          onSubmit={handleSearch}
          className="mt-4 flex flex-col gap-4 lg:flex-row lg:items-end"
        >
          <div className="flex-1">
            <label
              htmlFor="kb-search-query"
              className="mb-1.5 block text-xs font-medium text-zinc-300"
            >
              Query Text
            </label>
            <div className="relative">
              <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-zinc-500" />
              <input
                id="kb-search-query"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="e.g., How do I reset my Okta MFA authenticator on a new phone?"
                className="w-full rounded-md border border-zinc-800 bg-[#09090b] py-2 pr-3 pl-9 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-zinc-600 focus:outline-none"
              />
            </div>
          </div>

          <div className="w-full lg:w-64">
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <label htmlFor="kb-threshold" className="font-medium text-zinc-300">
                Similarity Threshold
              </label>
              <span className="font-mono font-semibold text-emerald-400">
                {threshold.toFixed(2)}
              </span>
            </div>
            <input
              id="kb-threshold"
              type="range"
              min={0.5}
              max={0.95}
              step={0.01}
              value={threshold}
              onChange={(e) => setThreshold(Number.parseFloat(e.target.value))}
              className="h-9 w-full cursor-pointer accent-emerald-500"
            />
          </div>

          <button
            type="submit"
            disabled={searching || !searchQuery.trim()}
            className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-zinc-100 px-4 text-xs font-semibold text-zinc-950 transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            {searching ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Search className="h-3.5 w-3.5" />
            )}
            <span>Run Search</span>
          </button>
        </form>

        {searchError && (
          <div className="mt-4 rounded-lg border border-rose-500/35 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
            {searchError}
          </div>
        )}

        {searchRan && !searchError && (
          <div className="mt-5 space-y-3">
            <div className="flex items-center justify-between text-xs text-zinc-400">
              <span>
                Found{" "}
                <span className="font-mono text-zinc-100">
                  {searchResults.length}
                </span>{" "}
                matching chunk{searchResults.length === 1 ? "" : "s"} ≥{" "}
                <span className="font-mono text-zinc-200">
                  {formatPercent(threshold, 0)}
                </span>
              </span>
            </div>

            {searchResults.length === 0 ? (
              <div className="rounded-lg border border-dashed border-zinc-800 py-8 text-center text-xs text-zinc-500">
                No chunks met the {formatPercent(threshold, 0)} similarity threshold.
                Try lowering the threshold or ingesting a matching SOP.
              </div>
            ) : (
              <div className="space-y-2.5">
                {searchResults.map((chunk, idx) => (
                  <div
                    key={chunk.id}
                    className="rounded-lg border border-zinc-800 bg-zinc-950/70 p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs text-zinc-500">
                          #{idx + 1}
                        </span>
                        <span className="text-sm font-semibold text-zinc-100">
                          {chunk.doc_title}
                        </span>
                      </div>
                      <span
                        className={`rounded-md border px-2 py-0.5 font-mono text-xs font-medium ${
                          chunk.similarity >= 0.8
                            ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-400"
                            : chunk.similarity >= 0.72
                              ? "border-cyan-500/30 bg-cyan-500/15 text-cyan-300"
                              : "border-amber-500/30 bg-amber-500/15 text-amber-300"
                        }`}
                      >
                        {formatPercent(chunk.similarity, 1)} match
                      </span>
                    </div>
                    <p className="mt-2.5 whitespace-pre-wrap text-xs leading-relaxed text-zinc-300">
                      {chunk.content}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
