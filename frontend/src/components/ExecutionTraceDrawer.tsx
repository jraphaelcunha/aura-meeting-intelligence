"use client";

import { useState } from "react";
import {
  Activity,
  ChevronDown,
  ChevronRight,
  Clock,
  Coins,
  Database,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import type { ExecutionTrace, QueryMode, RetrievedChunk } from "@/lib/types";

interface ExecutionTraceDrawerProps {
  trace?: ExecutionTrace;
  queryMode?: QueryMode;
  retrievedChunks?: RetrievedChunk[];
  unverifiedCitationsStripped?: number;
  onJumpToChunk?: (chunk: RetrievedChunk) => void;
}

const QUERY_MODE_LABELS: Record<QueryMode, string> = {
  qa_lookup: "QA Lookup",
  cross_meeting_synthesis: "Cross-Meeting Synthesis",
  structured_aggregation: "Structured Aggregation",
};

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
  const totalTokens = trace
    ? trace.prompt_tokens + trace.completion_tokens
    : 0;

  return (
    <div className="mt-3 rounded-xl glass-card overflow-hidden">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className="w-full flex items-center justify-between gap-2 px-3 py-2 text-left text-xs text-slate-700 hover:bg-white/55 transition-colors"
      >
        <div className="flex items-center gap-2 min-w-0 flex-wrap">
          {isOpen ? (
            <ChevronDown className="w-3.5 h-3.5 text-slate-500 shrink-0" />
          ) : (
            <ChevronRight className="w-3.5 h-3.5 text-slate-500 shrink-0" />
          )}
          <span className="font-semibold text-slate-800 flex items-center gap-1">
            <Activity className="w-3.5 h-3.5 text-teal-600" />
            Execution Trace
          </span>
          <span className="px-1.5 py-0.5 rounded bg-white/80 border border-white/90 shadow-xs font-mono text-[10px] text-slate-800">
            {QUERY_MODE_LABELS[resolvedMode]}
          </span>
          {trace && (
            <>
              <span className="font-mono text-[11px] text-slate-600">
                {trace.total_ms.toFixed(0)} ms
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
        <span className="font-mono text-[10px] text-slate-600 shrink-0">
          {retrievedChunks.length} chunk{retrievedChunks.length === 1 ? "" : "s"}
        </span>
      </button>

      {isOpen && (
        <div className="border-t border-slate-200/70 bg-white/45 backdrop-blur-md p-3 space-y-3 text-xs">
          {trace && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
                <span className="font-mono">
                  req: <strong className="text-slate-800">{trace.request_id}</strong>
                </span>
                <div className="flex items-center gap-2">
                  {unverifiedCitationsStripped > 0 ? (
                    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-amber-50/85 border border-amber-200/80 backdrop-blur-sm text-amber-900 font-medium shadow-[inset_0_1px_0_rgba(255,255,255,0.7)]">
                      <ShieldAlert className="w-3 h-3" />
                      {unverifiedCitationsStripped} unverified citation
                      {unverifiedCitationsStripped > 1 ? "s" : ""} stripped
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-emerald-50/85 border border-emerald-200/80 backdrop-blur-sm text-emerald-800 font-medium shadow-[inset_0_1px_0_rgba(255,255,255,0.7)]">
                      <ShieldCheck className="w-3 h-3" />
                      Citations verified
                    </span>
                  )}
                  {trace.refusal_triggered && (
                    <span className="px-1.5 py-0.5 rounded bg-rose-50/85 border border-rose-200/80 backdrop-blur-sm text-rose-800 font-medium shadow-[inset_0_1px_0_rgba(255,255,255,0.7)]">
                      Relevance Gate Abstained
                    </span>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <div className="rounded-lg border border-white/85 bg-white/65 backdrop-blur-sm shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06),inset_0_1px_0_rgba(255,255,255,0.9)] px-2.5 py-1.5">
                  <div className="flex items-center gap-1 text-[10px] uppercase tracking-wide text-slate-600">
                    <Database className="w-3 h-3 text-teal-600" />
                    Retrieval
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-900 mt-0.5">
                    {trace.retrieval_ms.toFixed(1)} ms
                  </div>
                </div>
                <div className="rounded-lg border border-white/85 bg-white/65 backdrop-blur-sm shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06),inset_0_1px_0_rgba(255,255,255,0.9)] px-2.5 py-1.5">
                  <div className="flex items-center gap-1 text-[10px] uppercase tracking-wide text-slate-600">
                    <Clock className="w-3 h-3 text-teal-600" />
                    LLM TTFT
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-900 mt-0.5">
                    {trace.llm_ttft_ms.toFixed(1)} ms
                  </div>
                </div>
                <div className="rounded-lg border border-white/85 bg-white/65 backdrop-blur-sm shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06),inset_0_1px_0_rgba(255,255,255,0.9)] px-2.5 py-1.5">
                  <div className="flex items-center gap-1 text-[10px] uppercase tracking-wide text-slate-600">
                    <Clock className="w-3 h-3 text-teal-600" />
                    LLM Total
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-900 mt-0.5">
                    {trace.llm_ms.toFixed(1)} ms
                  </div>
                </div>
                <div className="rounded-lg border border-white/85 bg-white/65 backdrop-blur-sm shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06),inset_0_1px_0_rgba(255,255,255,0.9)] px-2.5 py-1.5">
                  <div className="flex items-center gap-1 text-[10px] uppercase tracking-wide text-slate-600">
                    <Coins className="w-3 h-3 text-teal-600" />
                    Tokens / Cost
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-900 mt-0.5">
                    {trace.prompt_tokens}/{trace.completion_tokens} · $
                    {trace.estimated_cost_usd.toFixed(5)}
                  </div>
                </div>
              </div>
            </>
          )}

          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-600 mb-1.5">
              Retrieved Hybrid Chunks ({retrievedChunks.length})
            </div>
            {retrievedChunks.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-300/80 bg-white/40 backdrop-blur-sm p-2.5 text-slate-600 text-center">
                No chunks passed the retrieval / relevance threshold.
              </div>
            ) : (
              <div className="space-y-2 max-h-60 overflow-y-auto clinical-scroll pr-1">
                {retrievedChunks.map((chunk, idx) => (
                  <div
                    key={chunk.chunk_id || `${chunk.meeting_id}-${idx}`}
                    className="rounded-lg border border-white/85 bg-white/65 backdrop-blur-sm shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06),inset_0_1px_0_rgba(255,255,255,0.9)] p-2.5 space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <button
                          type="button"
                          onClick={() => onJumpToChunk?.(chunk)}
                          className="px-1.5 py-0.5 rounded bg-teal-50/90 border border-teal-200/90 text-teal-900 font-mono text-[10px] font-semibold hover:bg-teal-100/90 shadow-xs transition-colors"
                          title="Inspect this chunk in Transcript"
                        >
                          {chunk.short_code} @ {chunk.timestamp_label}
                        </button>
                        {chunk.speakers.length > 0 && (
                          <span className="text-[11px] text-slate-700 font-medium">
                            {chunk.speakers.join(", ")}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5 font-mono text-[10px] text-slate-700">
                        <span className="px-1.5 py-0.5 rounded bg-white/85 border border-slate-200/80 shadow-xs">
                          BM25 {chunk.bm25_score.toFixed(3)}
                        </span>
                        <span className="px-1.5 py-0.5 rounded bg-white/85 border border-slate-200/80 shadow-xs">
                          Vec {chunk.vector_score.toFixed(3)}
                        </span>
                        <span className="px-1.5 py-0.5 rounded bg-teal-50/90 border border-teal-200/80 text-teal-900 font-semibold shadow-xs">
                          RRF {chunk.rrf_score.toFixed(4)}
                        </span>
                      </div>
                    </div>
                    <p className="text-[11px] leading-relaxed text-slate-700 line-clamp-3 font-mono">
                      {chunk.excerpt}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
