"use client";

import { useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  FileText,
  Layers,
  Mic,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Users,
  X,
} from "lucide-react";
import type { MeetingListItem, MetricsSummary } from "@/lib/types";

interface MeetingSidebarProps {
  meetings: MeetingListItem[];
  isLoading: boolean;
  scopeMeetingId: string | null;
  inspectedMeetingId: string | null;
  scopeSpeaker: string | null;
  metrics: MetricsSummary | null;
  onSelectAllMeetings: () => void;
  onSelectMeeting: (meetingId: string) => void;
  onSelectSpeaker: (speaker: string | null) => void;
  onOpenUpload: (tab: "transcript" | "audio") => void;
  onDeleteMeeting: (meetingId: string) => Promise<void>;
}

export function MeetingSidebar({
  meetings,
  isLoading,
  scopeMeetingId,
  inspectedMeetingId,
  scopeSpeaker,
  metrics,
  onSelectAllMeetings,
  onSelectMeeting,
  onSelectSpeaker,
  onOpenUpload,
  onDeleteMeeting,
}: MeetingSidebarProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const availableSpeakers = useMemo(() => {
    const source = scopeMeetingId
      ? meetings.filter((m) => m.id === scopeMeetingId)
      : meetings;
    const set = new Set<string>();
    for (const m of source) {
      for (const s of m.speakers) {
        if (s.trim()) set.add(s.trim());
      }
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [meetings, scopeMeetingId]);

  const filteredMeetings = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return meetings;
    return meetings.filter(
      (m) =>
        m.title.toLowerCase().includes(q) ||
        m.short_code.toLowerCase().includes(q) ||
        m.meeting_date.toLowerCase().includes(q) ||
        m.speakers.some((s) => s.toLowerCase().includes(q))
    );
  }, [meetings, searchQuery]);

  const handleConfirmDelete = async (
    e: React.MouseEvent,
    meetingId: string
  ) => {
    e.stopPropagation();
    setDeletingId(meetingId);
    try {
      await onDeleteMeeting(meetingId);
    } finally {
      setDeletingId(null);
      setConfirmDeleteId(null);
    }
  };

  return (
    <aside className="w-full lg:w-[280px] xl:w-[300px] shrink-0 h-full flex flex-col glass-panel lg:rounded-2xl overflow-hidden">
      {/* Branding */}
      <div className="px-4 py-3.5 border-b border-slate-200/70 bg-white/40 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-teal-500 to-cyan-600 text-white flex items-center justify-center shadow-md shadow-teal-600/20 shrink-0">
            <Sparkles className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h1 className="text-sm font-semibold tracking-tight text-slate-900 truncate">
              Aura Meeting Intel
            </h1>
            <p className="text-[11px] text-slate-500 truncate">
              Clinical FDE Workbench
            </p>
          </div>
        </div>
        {metrics && metrics.total_queries > 0 && (
          <span
            title={`Grounded rate: ${(metrics.grounded_rate * 100).toFixed(0)}% | Avg: ${metrics.avg_total_ms.toFixed(0)}ms`}
            className="px-1.5 py-0.5 rounded-md bg-slate-100 border border-slate-200 font-mono text-[10px] text-slate-600 shrink-0"
          >
            {metrics.total_queries} Qs
          </span>
        )}
      </div>

      {/* Upload & Audio Actions */}
      <div className="p-3 border-b border-slate-200 space-y-2 bg-slate-50/50">
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => onOpenUpload("transcript")}
            className="inline-flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg bg-teal-600 text-white text-xs font-medium hover:bg-teal-700 shadow-sm transition-colors"
          >
            <Plus className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">Upload File</span>
          </button>
          <button
            type="button"
            onClick={() => onOpenUpload("audio")}
            className="inline-flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg border border-slate-300 bg-white text-slate-700 text-xs font-medium hover:bg-slate-50 hover:border-slate-400 transition-colors"
          >
            <Mic className="w-3.5 h-3.5 text-teal-600 shrink-0" />
            <span className="truncate">Audio / Mic</span>
          </button>
        </div>

        {/* Search */}
        <div className="relative">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search meetings or speakers..."
            className="w-full rounded-lg border border-slate-200 bg-white pl-8 pr-7 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery("")}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
              aria-label="Clear search"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {/* Scope & Speaker Filters */}
        <div className="space-y-1.5 pt-0.5">
          <button
            type="button"
            onClick={onSelectAllMeetings}
            className={`w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
              scopeMeetingId === null
                ? "bg-teal-50 border-teal-300 text-teal-900"
                : "bg-white border-slate-200 text-slate-700 hover:bg-slate-50"
            }`}
          >
            <span className="flex items-center gap-2">
              <Layers className="w-3.5 h-3.5 text-teal-600" />
              All Meetings Scope
            </span>
            <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-white/80 border border-slate-200 text-slate-600">
              {meetings.length}
            </span>
          </button>

          <div className="flex items-center gap-1.5">
            <Users className="w-3.5 h-3.5 text-slate-400 shrink-0 ml-1" />
            <select
              aria-label="Filter by speaker"
              value={scopeSpeaker || ""}
              onChange={(e) =>
                onSelectSpeaker(e.target.value ? e.target.value : null)
              }
              className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-700 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            >
              <option value="">All Speakers</option>
              {availableSpeakers.map((speaker) => (
                <option key={speaker} value={speaker}>
                  {speaker}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Meeting Cards */}
      <div className="flex-1 overflow-y-auto clinical-scroll p-2.5 space-y-2">
        {isLoading ? (
          <div className="space-y-2">
            {[1, 2, 3].map((n) => (
              <div
                key={n}
                className="rounded-xl border border-slate-200 p-3 space-y-2 animate-pulse bg-slate-50/70"
              >
                <div className="flex items-center justify-between">
                  <div className="h-4 w-10 rounded bg-slate-200" />
                  <div className="h-3 w-16 rounded bg-slate-200" />
                </div>
                <div className="h-4 w-4/5 rounded bg-slate-200" />
                <div className="h-3 w-2/3 rounded bg-slate-200" />
              </div>
            ))}
          </div>
        ) : filteredMeetings.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 p-5 text-center space-y-1.5 mt-2">
            <FileText className="w-6 h-6 text-slate-300 mx-auto" />
            <p className="text-xs font-medium text-slate-700">
              {meetings.length === 0
                ? "No meetings ingested yet"
                : "No meetings match your filter"}
            </p>
            <p className="text-[11px] text-slate-500">
              {meetings.length === 0
                ? "Upload a transcript or record audio to start."
                : "Try clearing the search query."}
            </p>
          </div>
        ) : (
          filteredMeetings.map((meeting) => {
            const isScoped = scopeMeetingId === meeting.id;
            const isInspected = inspectedMeetingId === meeting.id;
            const piiCount = meeting.pii_warnings.reduce(
              (acc, w) => acc + w.count,
              0
            );
            const piiTitle = meeting.pii_warnings
              .map((w) => `${w.category.toUpperCase()}: ${w.message}`)
              .join("\n");

            return (
              <div
                key={meeting.id}
                role="button"
                tabIndex={0}
                onClick={() => onSelectMeeting(meeting.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelectMeeting(meeting.id);
                  }
                }}
                className={`group rounded-xl border p-3 text-left transition-all cursor-pointer ${
                  isScoped
                    ? "border-teal-500 bg-teal-50/50 shadow-sm ring-1 ring-teal-500/20"
                    : isInspected
                      ? "border-teal-300 bg-white shadow-sm"
                      : "border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/60"
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span
                      className={`px-1.5 py-0.5 rounded font-mono text-[10px] font-bold ${
                        isScoped
                          ? "bg-teal-600 text-white"
                          : "bg-slate-100 text-slate-700 border border-slate-200"
                      }`}
                    >
                      {meeting.short_code}
                    </span>
                    {meeting.source_type === "audio" ? (
                      <Mic
                        className="w-3 h-3 text-teal-600 shrink-0"
                        aria-label="Audio source"
                      />
                    ) : (
                      <FileText
                        className="w-3 h-3 text-slate-400 shrink-0"
                        aria-label="Transcript source"
                      />
                    )}
                    <span className="font-mono text-[10px] text-slate-500 truncate">
                      {meeting.meeting_date}
                    </span>
                  </div>

                  <div className="flex items-center gap-1 shrink-0">
                    {piiCount > 0 && (
                      <span
                        title={piiTitle}
                        className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-800 font-mono text-[10px] font-semibold"
                      >
                        <AlertTriangle className="w-2.5 h-2.5 text-amber-600" />
                        PII {piiCount}
                      </span>
                    )}

                    {confirmDeleteId === meeting.id ? (
                      <div
                        className="flex items-center gap-0.5"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <button
                          type="button"
                          disabled={deletingId === meeting.id}
                          onClick={(e) => handleConfirmDelete(e, meeting.id)}
                          title="Confirm delete"
                          className="p-1 rounded bg-rose-600 text-white hover:bg-rose-700"
                        >
                          <Check className="w-3 h-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          title="Cancel delete"
                          className="p-1 rounded bg-slate-200 text-slate-700 hover:bg-slate-300"
                        >
                          <X className="w-3 h-3" />
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setConfirmDeleteId(meeting.id);
                        }}
                        title="Delete meeting"
                        className="p-1 rounded text-slate-400 opacity-0 group-hover:opacity-100 hover:text-rose-600 hover:bg-rose-50 transition-all"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                <div className="text-xs font-semibold text-slate-900 leading-snug line-clamp-2">
                  {meeting.title}
                </div>

                <div className="mt-2 flex items-center justify-between text-[10px] text-slate-500 font-mono">
                  <span>{meeting.speakers.length} spk</span>
                  <span>•</span>
                  <span>{meeting.decision_count} dec</span>
                  <span>•</span>
                  <span>{meeting.action_item_count} act</span>
                  {isInspected && !isScoped && (
                    <span
                      title="Currently open in Inspector"
                      className="text-teal-600 inline-flex items-center gap-0.5"
                    >
                      <CheckCircle2 className="w-3 h-3" />
                    </span>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
}
