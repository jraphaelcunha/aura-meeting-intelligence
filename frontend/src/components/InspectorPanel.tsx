"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  CheckSquare,
  Clock,
  Download,
  FileCheck2,
  FileText,
  ListChecks,
  MessageSquareText,
  ShieldAlert,
  Tag,
  User,
} from "lucide-react";
import { getExportUrl } from "@/lib/api";
import type {
  DecisionStatus,
  HighlightedTurnTarget,
  InspectorTab,
  MeetingDetail,
  Priority,
  RiskSeverity,
} from "@/lib/types";

interface InspectorPanelProps {
  meeting: MeetingDetail | null;
  isLoading: boolean;
  activeTab: InspectorTab;
  highlightedTurn: HighlightedTurnTarget | null;
  onTabChange: (tab: InspectorTab) => void;
  onJumpToTimestamp: (startSec: number) => void;
}

const SPEAKER_PALETTE = [
  "bg-teal-50 text-teal-800 border-teal-200",
  "bg-sky-50 text-sky-800 border-sky-200",
  "bg-indigo-50 text-indigo-800 border-indigo-200",
  "bg-amber-50 text-amber-800 border-amber-200",
  "bg-emerald-50 text-emerald-800 border-emerald-200",
  "bg-violet-50 text-violet-800 border-violet-200",
];

function getSpeakerBadgeStyle(speaker: string): string {
  let hash = 0;
  for (let i = 0; i < speaker.length; i += 1) {
    hash = (hash * 31 + speaker.charCodeAt(i)) >>> 0;
  }
  return SPEAKER_PALETTE[hash % SPEAKER_PALETTE.length];
}

function formatDuration(sec: number): string {
  if (!sec || sec <= 0) return "00:00";
  const hrs = Math.floor(sec / 3600);
  const mins = Math.floor((sec % 3600) / 60);
  const rem = sec % 60;
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
  }
  return `${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

function DecisionStatusBadge({ status }: { status: DecisionStatus }) {
  if (status === "ratified") {
    return (
      <span className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px] font-semibold uppercase tracking-wide">
        Ratified
      </span>
    );
  }
  if (status === "rejected_proposal") {
    return (
      <span className="px-2 py-0.5 rounded-full bg-rose-50 border border-rose-200 text-rose-800 text-[10px] font-semibold uppercase tracking-wide">
        Rejected Proposal
      </span>
    );
  }
  return (
    <span className="px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-[10px] font-semibold uppercase tracking-wide">
      Superseded
    </span>
  );
}

function PriorityBadge({ priority }: { priority: Priority }) {
  if (priority === "high") {
    return (
      <span className="px-1.5 py-0.5 rounded bg-rose-50 border border-rose-200 text-rose-800 text-[10px] font-semibold uppercase">
        High
      </span>
    );
  }
  if (priority === "medium") {
    return (
      <span className="px-1.5 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-800 text-[10px] font-semibold uppercase">
        Med
      </span>
    );
  }
  return (
    <span className="px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 text-slate-700 text-[10px] font-semibold uppercase">
      Low
    </span>
  );
}

function SeverityBadge({ severity }: { severity: RiskSeverity }) {
  if (severity === "high") {
    return (
      <span className="px-2 py-0.5 rounded-full bg-rose-50 border border-rose-200 text-rose-800 text-[10px] font-semibold uppercase">
        High Risk
      </span>
    );
  }
  if (severity === "medium") {
    return (
      <span className="px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-[10px] font-semibold uppercase">
        Medium Risk
      </span>
    );
  }
  return (
    <span className="px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-slate-700 text-[10px] font-semibold uppercase">
      Low Risk
    </span>
  );
}

export function InspectorPanel({
  meeting,
  isLoading,
  activeTab,
  highlightedTurn,
  onTabChange,
  onJumpToTimestamp,
}: InspectorPanelProps) {
  const [activePulseTurnIdx, setActivePulseTurnIdx] = useState<number | null>(
    null
  );
  const utteranceRefs = useRef<Map<number, HTMLDivElement>>(new Map());

  const resolvedTargetTurnIdx = useMemo(() => {
    if (!meeting || !highlightedTurn || highlightedTurn.meetingId !== meeting.id) {
      return null;
    }
    if (
      typeof highlightedTurn.turnIndex === "number" &&
      highlightedTurn.turnIndex >= 0
    ) {
      const exact = meeting.utterances.find(
        (u) => u.turn_index === highlightedTurn.turnIndex
      );
      if (exact) return exact.turn_index;
    }
    if (typeof highlightedTurn.startSec === "number" && meeting.utterances.length > 0) {
      let best = meeting.utterances[0];
      let bestDiff = Math.abs(best.start_sec - highlightedTurn.startSec);
      for (const u of meeting.utterances) {
        const diff = Math.abs(u.start_sec - highlightedTurn.startSec);
        if (diff < bestDiff) {
          best = u;
          bestDiff = diff;
        }
      }
      return best.turn_index;
    }
    return null;
  }, [meeting, highlightedTurn]);

  useEffect(() => {
    if (activeTab !== "transcript" || resolvedTargetTurnIdx === null) return;

    const timer = setTimeout(() => {
      const el = utteranceRefs.current.get(resolvedTargetTurnIdx);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        setActivePulseTurnIdx(resolvedTargetTurnIdx);
      }
    }, 60);

    const clearTimer = setTimeout(() => {
      setActivePulseTurnIdx(null);
    }, 2800);

    return () => {
      clearTimeout(timer);
      clearTimeout(clearTimer);
    };
  }, [activeTab, resolvedTargetTurnIdx, highlightedTurn?.nonce]);

  if (isLoading && !meeting) {
    return (
      <aside className="w-full lg:w-[390px] xl:w-[430px] shrink-0 h-full flex flex-col border-l border-slate-200 bg-white p-4 space-y-4 animate-pulse">
        <div className="h-5 w-2/3 rounded bg-slate-200" />
        <div className="h-4 w-1/2 rounded bg-slate-200" />
        <div className="grid grid-cols-4 gap-2">
          <div className="h-8 rounded bg-slate-200" />
          <div className="h-8 rounded bg-slate-200" />
          <div className="h-8 rounded bg-slate-200" />
          <div className="h-8 rounded bg-slate-200" />
        </div>
        <div className="space-y-3 pt-2">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-20 rounded-xl bg-slate-100" />
          ))}
        </div>
      </aside>
    );
  }

  if (!meeting) {
    return (
      <aside className="w-full lg:w-[390px] xl:w-[430px] shrink-0 h-full flex flex-col items-center justify-center border-l border-slate-200 bg-white p-6 text-center">
        <FileText className="w-8 h-8 text-slate-300 mb-2" />
        <h3 className="text-sm font-semibold text-slate-800">
          No Meeting Selected
        </h3>
        <p className="text-xs text-slate-500 mt-1 max-w-xs">
          Select a meeting from the library or click any citation pill to
          inspect the timestamped transcript and extracted artifacts.
        </p>
      </aside>
    );
  }

  const tabs: Array<{
    id: InspectorTab;
    label: string;
    count?: number;
    icon: React.ReactNode;
  }> = [
    {
      id: "transcript",
      label: "Transcript",
      count: meeting.utterances.length,
      icon: <MessageSquareText className="w-3.5 h-3.5" />,
    },
    {
      id: "decisions",
      label: "Decisions",
      count: meeting.decisions.length,
      icon: <FileCheck2 className="w-3.5 h-3.5" />,
    },
    {
      id: "actions",
      label: "Action Items",
      count: meeting.action_items.length,
      icon: <ListChecks className="w-3.5 h-3.5" />,
    },
    {
      id: "risks",
      label: "Risks & Summary",
      count: meeting.open_risks.length,
      icon: <ShieldAlert className="w-3.5 h-3.5" />,
    },
  ];

  return (
    <aside className="w-full lg:w-[390px] xl:w-[430px] shrink-0 h-full flex flex-col border-l border-slate-200 bg-white">
      {/* Inspector Header */}
      <div className="px-4 py-3 border-b border-slate-200 bg-slate-50/60 space-y-2.5 shrink-0">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 mb-1">
              <span className="px-1.5 py-0.5 rounded bg-teal-600 text-white font-mono text-[10px] font-bold">
                {meeting.short_code}
              </span>
              <span className="inline-flex items-center gap-1 font-mono text-[11px] text-slate-500">
                <Calendar className="w-3 h-3" />
                {meeting.meeting_date}
              </span>
              <span className="text-slate-300">•</span>
              <span className="inline-flex items-center gap-1 font-mono text-[11px] text-slate-500">
                <Clock className="w-3 h-3" />
                {formatDuration(meeting.duration_sec)}
              </span>
            </div>
            <h2 className="text-sm font-semibold text-slate-900 leading-snug truncate">
              {meeting.title}
            </h2>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <a
              href={getExportUrl(meeting.id, "md")}
              target="_blank"
              rel="noopener noreferrer"
              download
              title="Export Decisions, Actions & Risks as Markdown"
              className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-slate-300 bg-white text-[11px] font-medium text-slate-700 hover:bg-slate-50 hover:border-slate-400 transition-colors"
            >
              <Download className="w-3 h-3 text-teal-600" />
              MD
            </a>
            <a
              href={getExportUrl(meeting.id, "json")}
              target="_blank"
              rel="noopener noreferrer"
              download
              title="Export Decisions, Actions & Risks as JSON"
              className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-slate-300 bg-white text-[11px] font-medium text-slate-700 hover:bg-slate-50 hover:border-slate-400 transition-colors"
            >
              <Download className="w-3 h-3 text-teal-600" />
              JSON
            </a>
          </div>
        </div>

        {meeting.pii_warnings.length > 0 && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-2 flex items-start gap-2 text-[11px] text-amber-900">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" />
            <div className="leading-snug">
              <span className="font-semibold">Privacy Hygiene Notice: </span>
              {meeting.pii_warnings
                .map((w) => `${w.category.toUpperCase()} (${w.count})`)
                .join(", ")}{" "}
              detected on ingest. Raw transcript bodies are excluded from logs.
            </div>
          </div>
        )}
      </div>

      {/* Tabs */}
      <div className="grid grid-cols-4 border-b border-slate-200 bg-slate-50/40 shrink-0">
        {tabs.map((tab) => {
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onTabChange(tab.id)}
              className={`flex flex-col items-center justify-center gap-0.5 py-2 px-1 text-[11px] font-medium border-b-2 transition-colors ${
                active
                  ? "border-teal-600 text-teal-800 bg-white font-semibold"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              <div className="flex items-center gap-1">
                {tab.icon}
                <span className="truncate">{tab.label.split(" ")[0]}</span>
              </div>
              {typeof tab.count === "number" && (
                <span
                  className={`font-mono text-[10px] ${
                    active ? "text-teal-600" : "text-slate-400"
                  }`}
                >
                  {tab.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Tab Content */}
      <div className="flex-1 overflow-y-auto clinical-scroll p-3.5 space-y-3">
        {activeTab === "transcript" && (
          <>
            {meeting.utterances.length === 0 ? (
              <div className="text-xs text-slate-500 text-center py-8">
                No utterances available for this meeting.
              </div>
            ) : (
              <div className="space-y-2">
                {meeting.utterances.map((u) => {
                  const isHighlighted = activePulseTurnIdx === u.turn_index;
                  return (
                    <div
                      key={u.turn_index}
                      ref={(el) => {
                        if (el) {
                          utteranceRefs.current.set(u.turn_index, el);
                        } else {
                          utteranceRefs.current.delete(u.turn_index);
                        }
                      }}
                      className={`rounded-xl border p-3 transition-colors ${
                        isHighlighted
                          ? "border-teal-500 utterance-highlight"
                          : "border-slate-200/80 bg-slate-50/40 hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 mb-1.5">
                        <span
                          className={`inline-flex items-center px-2 py-0.5 rounded-md border text-[11px] font-semibold ${getSpeakerBadgeStyle(
                            u.speaker
                          )}`}
                        >
                          {u.speaker}
                        </span>
                        <span className="font-mono text-[10px] text-slate-500">
                          #{u.turn_index} · {u.timestamp_label}
                        </span>
                      </div>
                      <p className="text-xs leading-relaxed text-slate-800">
                        {u.text}
                      </p>
                    </div>
                  );
                })}
              </div>
            )}
          </>
        )}

        {activeTab === "decisions" && (
          <>
            {meeting.decisions.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-xs text-slate-500">
                No structured decisions were extracted from this meeting.
              </div>
            ) : (
              <div className="space-y-3">
                {meeting.decisions.map((d, idx) => (
                  <div
                    key={d.id || `${d.title}-${idx}`}
                    className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-xs font-semibold text-slate-900 leading-snug">
                        {d.title}
                      </h3>
                      <DecisionStatusBadge status={d.status} />
                    </div>
                    <p className="text-xs text-slate-700 leading-relaxed">
                      {d.decision}
                    </p>
                    {d.rationale && (
                      <div className="text-[11px] text-slate-600 bg-slate-50 rounded-lg px-2.5 py-2 border border-slate-100">
                        <span className="font-semibold text-slate-700">
                          Rationale:{" "}
                        </span>
                        {d.rationale}
                      </div>
                    )}
                    {d.verbatim_quote && (
                      <blockquote className="border-l-2 border-teal-400 pl-2.5 text-[11px] italic text-slate-500">
                        &ldquo;{d.verbatim_quote}&rdquo;
                      </blockquote>
                    )}
                    <div className="flex items-center justify-between pt-1 text-[11px] text-slate-500">
                      <span className="inline-flex items-center gap-1">
                        <User className="w-3 h-3" />
                        {d.owner || "Unassigned"}
                      </span>
                      <button
                        type="button"
                        onClick={() => onJumpToTimestamp(d.start_sec)}
                        className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200 text-teal-800 hover:bg-teal-100 transition-colors"
                      >
                        @ {d.timestamp_label}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}

        {activeTab === "actions" && (
          <>
            {meeting.action_items.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-xs text-slate-500">
                No action items were extracted from this meeting.
              </div>
            ) : (
              <div className="space-y-2.5">
                {meeting.action_items.map((a, idx) => (
                  <div
                    key={a.id || `${a.task}-${idx}`}
                    className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-start gap-2 min-w-0">
                        <CheckSquare className="w-3.5 h-3.5 text-teal-600 shrink-0 mt-0.5" />
                        <p className="text-xs font-medium text-slate-900 leading-snug">
                          {a.task}
                        </p>
                      </div>
                      <PriorityBadge priority={a.priority} />
                    </div>

                    {a.verbatim_quote && (
                      <blockquote className="border-l-2 border-slate-300 pl-2.5 text-[11px] italic text-slate-500">
                        &ldquo;{a.verbatim_quote}&rdquo;
                      </blockquote>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px] text-slate-600">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-800">
                          {a.owner}
                        </span>
                        {a.due_date && (
                          <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 text-slate-700">
                            Due {a.due_date}
                          </span>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => onJumpToTimestamp(a.start_sec)}
                        className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200 text-teal-800 hover:bg-teal-100 transition-colors"
                      >
                        @ {a.timestamp_label}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}

        {activeTab === "risks" && (
          <div className="space-y-4">
            {/* Executive Summary */}
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 space-y-2">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Executive Summary
              </div>
              <p className="text-xs leading-relaxed text-slate-800">
                {meeting.summary || "No executive summary generated yet."}
              </p>
              {meeting.topics.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {meeting.topics.map((topic) => (
                    <span
                      key={topic}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-white border border-slate-200 text-[10px] font-medium text-slate-700"
                    >
                      <Tag className="w-2.5 h-2.5 text-teal-600" />
                      {topic}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {/* Open Risks */}
            <div className="space-y-2">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Open Risks & Unresolved Questions ({meeting.open_risks.length})
              </div>
              {meeting.open_risks.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 p-5 text-center text-xs text-slate-500">
                  No open risks flagged in this meeting.
                </div>
              ) : (
                <div className="space-y-2.5">
                  {meeting.open_risks.map((r, idx) => (
                    <div
                      key={r.id || `${r.description}-${idx}`}
                      className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <SeverityBadge severity={r.severity} />
                        <button
                          type="button"
                          onClick={() => onJumpToTimestamp(r.start_sec)}
                          className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-teal-50 border border-teal-200 text-teal-800 hover:bg-teal-100 transition-colors"
                        >
                          @ {r.timestamp_label}
                        </button>
                      </div>
                      <p className="text-xs leading-relaxed text-slate-800">
                        {r.description}
                      </p>
                      {r.raised_by && (
                        <div className="text-[11px] text-slate-500">
                          Raised by{" "}
                          <span className="font-medium text-slate-700">
                            {r.raised_by}
                          </span>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
