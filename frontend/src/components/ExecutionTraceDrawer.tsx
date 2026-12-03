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
    <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50/80 overflow-hidden">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className="w-full flex items-center justify-between gap-2 px-3 py-2 text-left text-xs text-slate-600 hover:bg-slate-100/80 transition-colors"
      >
        <div className="flex items-center gap-2 min-w-0 flex-wrap">
          {isOpen ? (
            <ChevronDown className="w-3.5 h-3.5 text-slate-500 shrink-0" />
          ) : (
            <ChevronRight className="w-3.5 h-3.5 text-slate-500 shrink-0" />
          )}
          <span className="font-semibold text-slate-700 flex items-center gap-1">
            <Activity className="w-3.5 h-3.5 text-teal-600" />
            Execution Trace
          </span>
          <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px] text-slate-700">
            {QUERY_MODE_LABELS[resolvedMode]}
          </span>
          {trace && (
            <>
              <span className="font-mono text-[11px] text-slate-500">
                {trace.total_ms.toFixed(0)} ms
              </span>
              <span className="text-slate-300">•</span>
              <span className="font-mono text-[11px] text-slate-500">
                {totalTokens.toLocaleString()} tok
              </span>
              <span className="text-slate-300">•</span>
              <span className="font-mono text-[11px] text-slate-500">
                ${trace.estimated_cost_usd.toFixed(5)}
              </span>
            </>
          )}
        </div>
        <span className="font-mono text-[10px] text-slate-500 shrink-0">
          {retrievedChunks.length} chunk{retrievedChunks.length === 1 ? "" : "s"}
        </span>
      </button>

      {isOpen && (
        <div className="border-t border-slate-200 bg-white p-3 space-y-3 text-xs">
          {trace && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                <span className="font-mono">
                  req: <strong className="text-slate-700">{trace.request_id}</strong>
                </span>
                <div className="flex items-center gap-2">
                  {unverifiedCitationsStripped > 0 ? (
                    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-800 font-medium">
                      <ShieldAlert className="w-3 h-3" />
                      {unverifiedCitationsStripped} unverified citation
                      {unverifiedCitationsStripped > 1 ? "s" : ""} stripped
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-700 font-medium">
                      <ShieldCheck className="w-3 h-3" />
                      Citations verified
                    </span>
                  )}
                  {trace.refusal_triggered && (
                    <span className="px-1.5 py-0.5 rounded bg-rose-50 border border-rose-200 text-rose-700 font-medium">
                      Relevance Gate Abstained
                    </span>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <div className="rounded-md border border-slate-200 bg-slate-50/70 px-2.5 py-1.5">
                  <div className="flex items-center gap-1 text-[10px] uppercase tracking-wide text-slate-500">
                    <Database className="w-3 h-3 text-teal-600" />
                    Retrieval
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-800 mt-0.5">
                    {trace.retrieval_ms.toFixed(1)} ms
                  </div>
                </div>
                <div className="rounded-md border border-slate-200 bg-slate-50/70 px-2.5 py-1.5">
                  <div className="flex items-center gap-1 text-[10px] uppercase tracking-wide text-slate-500">
                    <Clock className="w-3 h-3 text-teal-600" />
                    LLM TTFT
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-800 mt-0.5">
                    {trace.llm_ttft_ms.toFixed(1)} ms
                  </div>
                </div>
                <div className="rounded-md border border-slate-200 bg-slate-50/70 px-2.5 py-1.5">
                  <div className="flex items-center gap-1 text-[10px] uppercase tracking-wide text-slate-500">
                    <Clock className="w-3 h-3 text-teal-600" />
                    LLM Total
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-800 mt-0.5">
                    {trace.llm_ms.toFixed(1)} ms
                  </div>
                </div>
                <div className="rounded-md border border-slate-200 bg-slate-50/70 px-2.5 py-1.5">
                  <div className="flex items-center gap-1 text-[10px] uppercase tracking-wide text-slate-500">
                    <Coins className="w-3 h-3 text-teal-600" />
                    Tokens / Cost
                  </div>
                  <div className="font-mono text-xs font-semibold text-slate-800 mt-0.5">
                    {trace.prompt_tokens}/{trace.completion_tokens} · $
                    {trace.estimated_cost_usd.toFixed(5)}
                  </div>
                </div>
              </div>
            </>
          )}

          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
              Retrieved Hybrid Chunks ({retrievedChunks.length})
            </div>
            {retrievedChunks.length === 0 ? (
              <div className="rounded-md border border-dashed border-slate-200 p-2.5 text-slate-500 text-center">
                No chunks passed the retrieval / relevance threshold.
              </div>
            ) : (
              <div className="space-y-2 max-h-60 overflow-y-auto clinical-scroll pr-1">
                {retrievedChunks.map((chunk, idx) => (
                  <div
                    key={chunk.chunk_id || `${chunk.meeting_id}-${idx}`}
                    className="rounded-md border border-slate-200 bg-slate-50/60 p-2.5 space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <button
                          type="button"
                          onClick={() => onJumpToChunk?.(chunk)}
                          className="px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200 text-teal-800 font-mono text-[10px] font-semibold hover:bg-teal-100 transition-colors"
                          title="Inspect this chunk in Transcript"
                        >
                          {chunk.short_code} @ {chunk.timestamp_label}
                        </button>
                        {chunk.speakers.length > 0 && (
                          <span className="text-[11px] text-slate-600 font-medium">
                            {chunk.speakers.join(", ")}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5 font-mono text-[10px] text-slate-600">
                        <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200">
                          BM25 {chunk.bm25_score.toFixed(3)}
                        </span>
                        <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200">
                          Vec {chunk.vector_score.toFixed(3)}
                        </span>
                        <span className="px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200 text-teal-800 font-semibold">
                          RRF {chunk.rrf_score.toFixed(4)}
                        </span>
                      </div>
                    </div>
                    <p className="text-[11px] leading-relaxed text-slate-600 line-clamp-3 font-mono">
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
