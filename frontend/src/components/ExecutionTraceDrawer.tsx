"use client";

import { useState } from "react";
import {
  Activity,
  ArrowUpRight,
  ChevronDown,
  ChevronRight,
  Clock,
  Coins,
  Database,
  Layers,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import type { ExecutionTrace, QueryMode, RetrievedChunk } from "@/lib/types";

interface ExecutionTraceDrawerProps {
  trace?: ExecutionTrace;
  queryMode?: QueryMode;
  retrievedChunks?: RetrievedChunk[];
  unverifiedCitationsStripped?: number;
  onJumpToChunk?: (chunk: RetrievedChunk) => void;
}

const QUERY_MODE_META: Record<
  QueryMode,
  { label: string; description: string }
> = {
  qa_lookup: {
    label: "QA Lookup",
    description:
      "Hybrid keyword (BM25) + semantic vector search scoped to the active meeting/speaker filter.",
  },
  cross_meeting_synthesis: {
    label: "Cross-Meeting Synthesis",
    description:
      "Chronological retrieval across multiple meetings with per-meeting diversity caps to track changes over time.",
  },
  structured_aggregation: {
    label: "Structured Aggregation",
    description:
      "Combines ingest-time extracted decisions, action items, and risks with hybrid transcript retrieval.",
  },
};

function formatLatency(ms: number): string {
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(2)} s`;
  }
  return `${ms.toFixed(0)} ms`;
}

export function ExecutionTraceDrawer({
  trace,
  queryMode,
  retrievedChunks = [],
  unverifiedCitationsStripped = 0,
  onJumpToChunk,
}: ExecutionTraceDrawerProps) {
  const [isOpen, setIsOpen] = useState(false);

  if (!trace && retrievedChunks.length === 0) {
    return null;
  }

  const resolvedMode = trace?.query_mode || queryMode || "qa_lookup";
  const modeMeta = QUERY_MODE_META[resolvedMode];
  const totalTokens = trace
    ? trace.prompt_tokens + trace.completion_tokens
    : 0;

  const totalMs = Math.max(trace?.total_ms || 0, 1);
  const retrievalPct = trace
    ? Math.min(100, Math.max(2, (trace.retrieval_ms / totalMs) * 100))
    : 0;
  const ttftPct = trace
    ? Math.min(100 - retrievalPct, Math.max(2, (trace.llm_ttft_ms / totalMs) * 100))
    : 0;
  const genMs = trace ? Math.max(0, trace.llm_ms - trace.llm_ttft_ms) : 0;
  const genPct = Math.max(0, 100 - retrievalPct - ttftPct);

  return (
    <div className="mt-3 rounded-xl glass-card overflow-hidden">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className="w-full flex items-center justify-between gap-2 px-3.5 py-2.5 text-left text-xs text-slate-700 hover:bg-white/60 transition-colors"
      >
        <div className="flex items-center gap-2 min-w-0 flex-wrap">
          {isOpen ? (
            <ChevronDown className="w-3.5 h-3.5 text-slate-500 shrink-0" />
          ) : (
            <ChevronRight className="w-3.5 h-3.5 text-slate-500 shrink-0" />
          )}
          <span className="font-semibold text-slate-800 flex items-center gap-1.5">
            <Activity className="w-3.5 h-3.5 text-teal-600" />
            Response Details &amp; Trace
          </span>
          <span className="px-2 py-0.5 rounded-full bg-teal-50/90 border border-teal-200/80 font-medium text-[10px] text-teal-900">
            {modeMeta.label}
          </span>
          {trace && (
            <>
              <span className="font-mono text-[11px] font-semibold text-slate-700">
                {formatLatency(trace.total_ms)}
              </span>
              <span className="text-slate-300">•</span>
              <span className="font-mono text-[11px] text-slate-600">
                {totalTokens.toLocaleString()} tok
              </span>
              <span className="text-slate-300">•</span>
              <span className="font-mono text-[11px] text-slate-600">
                ${trace.estimated_cost_usd.toFixed(5)}
              </span>
            </>
          )}
        </div>
        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-white/80 border border-slate-200/80 text-slate-600 shrink-0">
          {retrievedChunks.length} source{retrievedChunks.length === 1 ? "" : "s"}
        </span>
      </button>

      {isOpen && (
        <div className="border-t border-slate-200/70 bg-white/50 backdrop-blur-md p-3.5 space-y-4 text-xs">
          {/* Section 1: Strategy & Safety Summary */}
          <div className="rounded-lg border border-white/85 bg-white/70 p-3 space-y-2.5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="space-y-0.5 min-w-0 flex-1">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-800">
                  <Layers className="w-3.5 h-3.5 text-teal-600 shrink-0" />
                  Strategy: {modeMeta.label}
                </div>
                <p className="text-[11px] text-slate-600 leading-relaxed">
                  {modeMeta.description}
                </p>
              </div>
              {trace && (
                <span
                  className="font-mono text-[10px] text-slate-500 px-1.5 py-0.5 rounded bg-slate-100/80 border border-slate-200/70 shrink-0"
                  title="Correlation Request ID"
                >
                  req:{trace.request_id.slice(0, 8)}
                </span>
              )}
            </div>

            {trace && (
              <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-slate-100">
                {trace.refusal_triggered ? (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-50 border border-rose-200 text-rose-800 text-[10px] font-semibold">
                    <ShieldAlert className="w-3 h-3" />
                    Relevance Gate: Abstained (Out of Scope)
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px] font-semibold">
                    <ShieldCheck className="w-3 h-3" />
                    Relevance Gate: Passed
                  </span>
                )}

                {unverifiedCitationsStripped > 0 ? (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-900 text-[10px] font-semibold">
                    <ShieldAlert className="w-3 h-3" />
                    Citation Verifier: {unverifiedCitationsStripped} unverified stripped
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px] font-semibold">
                    <ShieldCheck className="w-3 h-3" />
                    Citation Verifier: All citations verified
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Section 2: Latency Breakdown & Token Cost */}
          {trace && (
            <div className="space-y-2">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wide text-slate-600">
                <span>Performance Breakdown</span>
                <span className="font-mono text-slate-800 normal-case">
                  Total: {formatLatency(trace.total_ms)}
                </span>
              </div>

              {/* Proportional Visual Bar */}
              <div className="h-2 w-full rounded-full bg-slate-200/70 overflow-hidden flex">
                <div
                  className="bg-teal-500 h-full transition-all"
                  style={{ width: `${retrievalPct}%` }}
                  title={`Retrieval: ${formatLatency(trace.retrieval_ms)}`}
                />
                <div
                  className="bg-sky-500 h-full transition-all"
                  style={{ width: `${ttftPct}%` }}
                  title={`First Token (TTFT): ${formatLatency(trace.llm_ttft_ms)}`}
                />
                <div
                  className="bg-indigo-500 h-full transition-all"
                  style={{ width: `${genPct}%` }}
                  title={`Stream Generation: ${formatLatency(genMs)}`}
                />
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <div className="rounded-lg border border-white/85 bg-white/75 px-2.5 py-2">
                  <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wide text-slate-500">
                    <span className="w-2 h-2 rounded-full bg-teal-500" />
                    <Database className="w-3 h-3 text-teal-600" />
                    Retrieval
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-900 mt-0.5">
                    {formatLatency(trace.retrieval_ms)}
                  </div>
                </div>

                <div className="rounded-lg border border-white/85 bg-white/75 px-2.5 py-2">
                  <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wide text-slate-500">
                    <span className="w-2 h-2 rounded-full bg-sky-500" />
                    <Clock className="w-3 h-3 text-sky-600" />
                    First Token
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-900 mt-0.5">
                    {formatLatency(trace.llm_ttft_ms)}
                  </div>
                </div>

                <div className="rounded-lg border border-white/85 bg-white/75 px-2.5 py-2">
                  <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wide text-slate-500">
                    <span className="w-2 h-2 rounded-full bg-indigo-500" />
                    <Sparkles className="w-3 h-3 text-indigo-600" />
                    LLM Total
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-900 mt-0.5">
                    {formatLatency(trace.llm_ms)}
                  </div>
                </div>

                <div className="rounded-lg border border-white/85 bg-white/75 px-2.5 py-2">
                  <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wide text-slate-500">
                    <Coins className="w-3 h-3 text-amber-600" />
                    Tokens / Cost
                  </div>
                  <div className="font-mono text-[11px] font-semibold text-slate-900 mt-0.5">
                    {trace.prompt_tokens} in · {trace.completion_tokens} out
                  </div>
                  <div className="font-mono text-[10px] text-slate-500">
                    est. ${trace.estimated_cost_usd.toFixed(5)}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Section 3: Retrieved Hybrid Evidence */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wide text-slate-600">
              <span>Retrieved Evidence ({retrievedChunks.length})</span>
              <span className="text-[10px] font-normal normal-case text-slate-500">
                Ranked by Hybrid RRF (Semantic + Keyword)
              </span>
            </div>

            {retrievedChunks.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-300/80 bg-white/40 p-3 text-slate-600 text-center">
                No transcript chunks passed the dual relevance threshold.
              </div>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto clinical-scroll pr-1">
                {retrievedChunks.map((chunk, idx) => {
                  const vecPct = Math.round(
                    Math.min(1, Math.max(0, chunk.vector_score)) * 100
                  );
                  return (
                    <div
                      key={chunk.chunk_id || `${chunk.meeting_id}-${idx}`}
                      className="rounded-lg border border-white/85 bg-white/75 p-2.5 space-y-2 shadow-[0_2px_10px_-4px_rgba(15,23,42,0.05)]"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5 flex-wrap min-w-0">
                          <span className="inline-flex items-center justify-center w-5 h-5 rounded-md bg-slate-900 text-white font-mono text-[10px] font-bold shrink-0">
                            #{idx + 1}
                          </span>
                          <button
                            type="button"
                            onClick={() => onJumpToChunk?.(chunk)}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-teal-50 border border-teal-200 text-teal-900 font-mono text-[10px] font-semibold hover:bg-teal-100 transition-colors"
                            title="Jump to this exact turn in the Transcript Inspector"
                          >
                            {chunk.short_code} @ {chunk.timestamp_label}
                            <ArrowUpRight className="w-3 h-3" />
                          </button>
                          <span className="text-[11px] font-medium text-slate-700 truncate max-w-[180px]">
                            {chunk.meeting_title}
                          </span>
                        </div>

                        <div className="flex items-center gap-1.5 font-mono text-[10px]">
                          <span
                            className="px-1.5 py-0.5 rounded bg-sky-50 border border-sky-200/80 text-sky-900"
                            title="Semantic cosine similarity (0-100%)"
                          >
                            Vec {vecPct}%
                          </span>
                          <span
                            className="px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200/80 text-slate-700"
                            title="Lexical BM25 / ts_rank_cd score"
                          >
                            BM25 {chunk.bm25_score.toFixed(2)}
                          </span>
                          <span
                            className="px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200 text-teal-900 font-semibold"
                            title="Reciprocal Rank Fusion combined score"
                          >
                            RRF {chunk.rrf_score.toFixed(4)}
                          </span>
                        </div>
                      </div>

                      {chunk.speakers.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1">
                          {chunk.speakers.map((sp) => (
                            <span
                              key={sp}
                              className="px-1.5 py-0.5 rounded bg-slate-100/90 text-[10px] font-medium text-slate-700"
                            >
                              {sp}
                            </span>
                          ))}
                        </div>
                      )}

                      <p className="text-[11.5px] leading-relaxed text-slate-700 line-clamp-3 bg-slate-50/80 rounded-md px-2.5 py-1.5 border border-slate-200/60">
                        {chunk.excerpt}
                      </p>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
