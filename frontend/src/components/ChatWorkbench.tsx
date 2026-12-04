"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  HelpCircle,
  Loader2,
  RotateCcw,
  Send,
  ShieldAlert,
  Sparkles,
  Square,
  User,
} from "lucide-react";
import type {
  Citation,
  GroundednessStatus,
  MeetingListItem,
  RetrievedChunk,
  UiChatMessage,
} from "@/lib/types";
import { CitationPill } from "./CitationPill";
import { ExecutionTraceDrawer } from "./ExecutionTraceDrawer";

interface ChatWorkbenchProps {
  meetings: MeetingListItem[];
  scopeMeetingId: string | null;
  scopeSpeaker: string | null;
  messages: UiChatMessage[];
  isStreaming: boolean;
  onSendQuery: (query: string) => void;
  onStopStreaming: () => void;
  onClearChat: () => void;
  onClearScope: () => void;
  onCitationClick: (citation: Citation) => void;
  onJumpToChunk: (chunk: RetrievedChunk) => void;
}

const STARTER_QUERIES = [
  "How did the pilot launch date change?",
  "List all action items for Priya Nair",
  "Why did Priya push back on voice diaries?",
  "What budget was approved for Germany?",
];

function GroundednessBadge({ status }: { status?: GroundednessStatus }) {
  if (!status) return null;

  if (status === "grounded") {
    return (
      <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border border-emerald-200 bg-emerald-50 text-emerald-800 text-[11px] font-semibold">
        <CheckCircle2 className="w-3 h-3 text-emerald-600" />
        Grounded
      </span>
    );
  }
  if (status === "partial") {
    return (
      <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border border-amber-200 bg-amber-50 text-amber-800 text-[11px] font-semibold">
        <AlertTriangle className="w-3 h-3 text-amber-600" />
        Partial Evidence
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border border-rose-200 bg-rose-50 text-rose-800 text-[11px] font-semibold">
      <ShieldAlert className="w-3 h-3 text-rose-600" />
      Not Discussed
    </span>
  );
}

function parseTimestampToSec(label: string): number {
  const parts = label.split(":").map((n) => Number.parseInt(n, 10));
  if (parts.some((n) => Number.isNaN(n))) return 0;
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  return 0;
}

function renderInlineFormatting(
  text: string,
  citations: Citation[],
  meetings: MeetingListItem[],
  onCitationClick: (citation: Citation) => void,
  keyPrefix: string
): React.ReactNode[] {
  // Match bracketed citations like [M1 @ 04:55 | Priya Nair] or bold **...** or inline `...`
  const tokenRegex =
    /(\[M\d+\s*@\s*[\d:]+\s*\|\s*[^\]\n]+\]|\*\*[^*\n]+\*\*|`[^`\n]+`)/g;
  const parts = text.split(tokenRegex);

  return parts.map((part, idx) => {
    const key = `${keyPrefix}-${idx}`;
    const citMatch = part.match(
      /^\[(M\d+)\s*@\s*([\d:]+)\s*\|\s*([^\]\n]+)\]$/
    );
    if (citMatch) {
      const [, shortCode, tsLabel, speakerRaw] = citMatch;
      const speaker = speakerRaw.trim();
      const matched =
        citations.find(
          (c) =>
            c.short_code === shortCode &&
            (c.timestamp_label === tsLabel ||
              c.speaker.toLowerCase() === speaker.toLowerCase())
        ) ||
        citations.find((c) => c.short_code === shortCode);

      if (matched) {
        return (
          <CitationPill
            key={key}
            citation={matched}
            label={part}
            onClick={onCitationClick}
          />
        );
      }

      const meeting = meetings.find((m) => m.short_code === shortCode);
      if (meeting) {
        return (
          <CitationPill
            key={key}
            citation={{
              code: part.slice(1, -1),
              meeting_id: meeting.id,
              short_code: shortCode,
              timestamp_label: tsLabel,
              start_sec: parseTimestampToSec(tsLabel),
              speaker,
              turn_index: -1,
            }}
            label={part}
            onClick={onCitationClick}
          />
        );
      }

      return (
        <span
          key={key}
          className="inline-block px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 font-mono text-[11px] text-slate-700"
        >
          {part}
        </span>
      );
    }

    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={key} className="font-semibold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      );
    }

    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={key}
          className="px-1 py-0.5 rounded bg-slate-100 border border-slate-200 font-mono text-[11px] text-slate-800"
        >
          {part.slice(1, -1)}
        </code>
      );
    }

    return <span key={key}>{part}</span>;
  });
}

function FormattedAnswer({
  content,
  citations,
  meetings,
  onCitationClick,
}: {
  content: string;
  citations: Citation[];
  meetings: MeetingListItem[];
  onCitationClick: (citation: Citation) => void;
}) {
  const lines = content.split("\n");
  const blocks: React.ReactNode[] = [];

  lines.forEach((line, lineIdx) => {
    const trimmed = line.trim();
    if (!trimmed) {
      blocks.push(<div key={`sp-${lineIdx}`} className="h-2" />);
      return;
    }

    const bulletMatch = trimmed.match(/^[-*•]\s+(.*)$/);
    const numberedMatch = trimmed.match(/^(\d+\.)\s+(.*)$/);

    if (bulletMatch) {
      blocks.push(
        <div key={`li-${lineIdx}`} className="flex items-start gap-2 pl-1 my-0.5">
          <span className="mt-2 w-1.5 h-1.5 rounded-full bg-teal-500 shrink-0" />
          <div className="leading-relaxed">
            {renderInlineFormatting(
              bulletMatch[1],
              citations,
              meetings,
              onCitationClick,
              `b-${lineIdx}`
            )}
          </div>
        </div>
      );
      return;
    }

    if (numberedMatch) {
      blocks.push(
        <div key={`oli-${lineIdx}`} className="flex items-start gap-2 pl-1 my-0.5">
          <span className="font-mono text-xs font-semibold text-teal-700 mt-0.5 shrink-0">
            {numberedMatch[1]}
          </span>
          <div className="leading-relaxed">
            {renderInlineFormatting(
              numberedMatch[2],
              citations,
              meetings,
              onCitationClick,
              `n-${lineIdx}`
            )}
          </div>
        </div>
      );
      return;
    }

    if (trimmed.startsWith("## ") || trimmed.startsWith("### ")) {
      const headingText = trimmed.startsWith("### ")
        ? trimmed.slice(4)
        : trimmed.slice(3);
      blocks.push(
        <div
          key={`h-${lineIdx}`}
          className="flex items-center gap-2 pt-2.5 pb-1 border-b border-slate-200/70"
        >
          <span className="w-1 h-3.5 rounded-full bg-teal-500 shrink-0" />
          <h4 className="text-[12px] font-bold tracking-tight text-slate-900">
            {renderInlineFormatting(
              headingText,
              citations,
              meetings,
              onCitationClick,
              `h-${lineIdx}`
            )}
          </h4>
        </div>
      );
      return;
    }

    if (trimmed.startsWith("> ")) {
      blocks.push(
        <blockquote
          key={`q-${lineIdx}`}
          className="my-1.5 pl-3 py-1 border-l-2 border-teal-400 bg-teal-50/40 rounded-r-md text-[12.5px] italic text-slate-700 leading-relaxed"
        >
          {renderInlineFormatting(
            trimmed.slice(2),
            citations,
            meetings,
            onCitationClick,
            `q-${lineIdx}`
          )}
        </blockquote>
      );
      return;
    }

    blocks.push(
      <p key={`p-${lineIdx}`} className="leading-relaxed">
        {renderInlineFormatting(
          line,
          citations,
          meetings,
          onCitationClick,
          `p-${lineIdx}`
        )}
      </p>
    );
  });

  return <div className="text-[13px] text-slate-800 space-y-1.5">{blocks}</div>;
}

export function ChatWorkbench({
  meetings,
  scopeMeetingId,
  scopeSpeaker,
  messages,
  isStreaming,
  onSendQuery,
  onStopStreaming,
  onClearChat,
  onClearScope,
  onCitationClick,
  onJumpToChunk,
}: ChatWorkbenchProps) {
  const [input, setInput] = useState("");
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const scopedMeeting = scopeMeetingId
    ? meetings.find((m) => m.id === scopeMeetingId) || null
    : null;

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isStreaming) return;
    setInput("");
    onSendQuery(trimmed);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <section className="flex-1 min-w-0 h-full flex flex-col glass-panel lg:rounded-2xl overflow-hidden">
      {/* Scope Header */}
      <header className="px-4 py-3 border-b border-slate-200/70 bg-white/45 backdrop-blur-md flex flex-wrap items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-2 flex-wrap min-w-0">
          <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
            Active Scope
          </span>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border border-teal-200 bg-teal-50 text-teal-900 text-xs font-medium">
            {scopedMeeting ? (
              <>
                <span className="font-mono font-bold text-teal-700">
                  {scopedMeeting.short_code}
                </span>
                <span className="truncate max-w-[220px]">
                  {scopedMeeting.title}
                </span>
              </>
            ) : (
              <span>All Meetings ({meetings.length})</span>
            )}
          </span>
          {scopeSpeaker && (
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full border border-slate-200 bg-slate-100 text-slate-800 text-xs font-medium">
              Speaker: {scopeSpeaker}
            </span>
          )}
          {(scopeMeetingId || scopeSpeaker) && (
            <button
              type="button"
              onClick={onClearScope}
              className="text-[11px] font-medium text-slate-500 hover:text-teal-700 underline underline-offset-2"
            >
              Reset scope
            </button>
          )}
        </div>

        {messages.length > 0 && (
          <button
            type="button"
            disabled={isStreaming}
            onClick={onClearChat}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-600 hover:text-slate-900 hover:bg-slate-50 disabled:opacity-50 transition-colors"
          >
            <RotateCcw className="w-3 h-3" />
            New Chat
          </button>
        )}
      </header>

      {/* Thread */}
      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto clinical-scroll px-4 sm:px-6 py-5 space-y-5"
      >
        {messages.length === 0 ? (
          <div className="max-w-2xl mx-auto mt-6 sm:mt-12 space-y-6">
            <div className="rounded-2xl glass-card p-6 space-y-3">
              <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-teal-50/80 border border-teal-200/80 text-teal-800 text-xs font-medium">
                <Sparkles className="w-3.5 h-3.5 text-teal-600" />
                Grounded Citation-Verified Q&A
              </div>
              <h2 className="text-lg font-semibold text-slate-900 tracking-tight">
                Ask across transcripts, decisions, and speaker commitments
              </h2>
              <p className="text-xs leading-relaxed text-slate-600">
                Every response runs prefiltered hybrid search (BM25 + pgvector
                RRF), checks dual relevance gates to prevent hallucination on
                out-of-scope topics, and links inline citations directly to the
                timestamped transcript turn.
              </p>
            </div>

            <div className="space-y-2.5">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500 px-1">
                <HelpCircle className="w-3.5 h-3.5 text-teal-600" />
                ONCO-204 Evaluation Starter Prompts
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {STARTER_QUERIES.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={isStreaming}
                    onClick={() => onSendQuery(prompt)}
                    className="text-left rounded-xl glass-card px-3.5 py-3 text-xs font-medium text-slate-800 hover:border-teal-400/80 hover:bg-teal-50/60 hover:text-teal-950 hover:-translate-y-0.5 transition-all"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-5">
            {messages.map((msg) => {
              if (msg.role === "user") {
                return (
                  <div key={msg.id} className="flex justify-end">
                    <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-slate-900 text-white px-4 py-2.5 shadow-sm flex items-start gap-2.5">
                      <User className="w-4 h-4 text-teal-400 shrink-0 mt-0.5" />
                      <p className="text-[13px] leading-relaxed whitespace-pre-wrap">
                        {msg.content}
                      </p>
                    </div>
                  </div>
                );
              }

              const citations = msg.citations || [];

              return (
                <div
                  key={msg.id}
                  className="rounded-2xl glass-card p-4 sm:p-5 space-y-3"
                >
                  {/* Top Bar */}
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2">
                      <div className="w-6 h-6 rounded-md bg-teal-50 border border-teal-200 text-teal-700 flex items-center justify-center">
                        <Bot className="w-3.5 h-3.5" />
                      </div>
                      <span className="text-xs font-semibold text-slate-800">
                        Aura Analyst
                      </span>
                      {msg.isStreaming && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-teal-700 font-medium">
                          <Loader2 className="w-3 h-3 animate-spin" />
                          Streaming...
                        </span>
                      )}
                    </div>
                    <GroundednessBadge status={msg.groundedness} />
                  </div>

                  {/* Body */}
                  {msg.error ? (
                    <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                      {msg.error}
                    </div>
                  ) : msg.content ? (
                    <FormattedAnswer
                      content={msg.content}
                      citations={citations}
                      meetings={meetings}
                      onCitationClick={onCitationClick}
                    />
                  ) : (
                    <div className="flex items-center gap-2 text-xs text-slate-400 py-1">
                      <Loader2 className="w-3.5 h-3.5 animate-spin text-teal-600" />
                      Retrieving hybrid transcript evidence...
                    </div>
                  )}

                  {/* Verified Citations Footer */}
                  {citations.length > 0 && !msg.isStreaming && (
                    <div className="pt-2.5 border-t border-slate-200/70 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                          Verified Sources ({citations.length})
                        </span>
                        <span className="text-[10px] text-slate-400">
                          Click a citation to inspect the exact turn
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {citations.map((cit, i) => (
                          <CitationPill
                            key={`${cit.meeting_id}-${cit.turn_index}-${i}`}
                            citation={cit}
                            onClick={onCitationClick}
                          />
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Execution Trace Drawer */}
                  <ExecutionTraceDrawer
                    trace={msg.trace}
                    queryMode={msg.queryMode}
                    retrievedChunks={msg.retrievedChunks}
                    unverifiedCitationsStripped={msg.unverifiedCitationsStripped}
                    onJumpToChunk={onJumpToChunk}
                  />
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Starter Chip Strip + Composer */}
      <div className="border-t border-slate-200/70 bg-white/55 backdrop-blur-md px-4 py-3 shrink-0 space-y-2.5">
        {messages.length > 0 && (
          <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5 clinical-scroll">
            {STARTER_QUERIES.map((prompt) => (
              <button
                key={prompt}
                type="button"
                disabled={isStreaming}
                onClick={() => onSendQuery(prompt)}
                className="shrink-0 px-2.5 py-1 rounded-full border border-slate-200 bg-slate-50 text-[11px] font-medium text-slate-600 hover:border-teal-300 hover:bg-teal-50 hover:text-teal-800 disabled:opacity-50 transition-colors"
              >
                {prompt}
              </button>
            ))}
          </div>
        )}

        <form onSubmit={handleSubmit} className="flex items-end gap-2">
          <textarea
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              scopedMeeting
                ? `Ask about ${scopedMeeting.short_code}...`
                : "Ask about decisions, timelines, action items, or risks..."
            }
            className="flex-1 resize-none rounded-xl border border-slate-300 bg-slate-50/70 px-3.5 py-2.5 text-xs sm:text-[13px] text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20 max-h-32"
          />
          {isStreaming ? (
            <button
              type="button"
              onClick={onStopStreaming}
              className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700 shrink-0 transition-colors"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
              Stop
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim() || meetings.length === 0}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700 disabled:opacity-45 shrink-0 transition-colors shadow-sm"
            >
              <Send className="w-3.5 h-3.5" />
              Ask
            </button>
          )}
        </form>
      </div>
    </section>
  );
}
