"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, RefreshCw, WifiOff } from "lucide-react";
import {
  deleteMeeting,
  fetchMeetingDetail,
  fetchMeetings,
  fetchMetrics,
  streamChat,
} from "@/lib/api";
import type {
  ChatMessage,
  Citation,
  HighlightedTurnTarget,
  InspectorTab,
  MeetingDetail,
  MeetingListItem,
  MetricsSummary,
  RetrievedChunk,
  UiChatMessage,
} from "@/lib/types";
import { ChatWorkbench } from "@/components/ChatWorkbench";
import { InspectorPanel } from "@/components/InspectorPanel";
import { MeetingSidebar } from "@/components/MeetingSidebar";
import { UploadModal, type UploadModalTab } from "@/components/UploadModal";

type MobilePane = "library" | "chat" | "inspector";

export default function HomePage() {
  const [meetings, setMeetings] = useState<MeetingListItem[]>([]);
  const [isLoadingMeetings, setIsLoadingMeetings] = useState(true);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  // Scope controls for Chat Q&A
  const [scopeMeetingId, setScopeMeetingId] = useState<string | null>(null);
  const [scopeSpeaker, setScopeSpeaker] = useState<string | null>(null);

  // Inspector synchronization + in-memory MeetingDetail cache
  const [inspectedMeetingId, setInspectedMeetingId] = useState<string | null>(
    null
  );
  const [detailsCache, setDetailsCache] = useState<
    Record<string, MeetingDetail>
  >({});
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("transcript");
  const [highlightedTurn, setHighlightedTurn] =
    useState<HighlightedTurnTarget | null>(null);

  // Chat state
  const [messages, setMessages] = useState<UiChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);

  // Telemetry & Modal state
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [uploadInitialTab, setUploadInitialTab] =
    useState<UploadModalTab>("transcript");
  const [mobilePane, setMobilePane] = useState<MobilePane>("chat");

  const loadMeetingDetail = useCallback(
    async (meetingId: string, forceRefresh = false) => {
      if (!forceRefresh && detailsCache[meetingId]) {
        return detailsCache[meetingId];
      }
      setIsLoadingDetail(true);
      try {
        const detail = await fetchMeetingDetail(meetingId);
        setDetailsCache((prev) => ({ ...prev, [meetingId]: detail }));
        return detail;
      } catch (err) {
        setBackendError(
          err instanceof Error
            ? `Could not load meeting detail: ${err.message}`
            : "Could not load meeting detail."
        );
        return null;
      } finally {
        setIsLoadingDetail(false);
      }
    },
    [detailsCache]
  );

  const loadWorkspace = useCallback(async () => {
    setIsLoadingMeetings(true);
    setBackendError(null);
    try {
      const [list, metricsRes] = await Promise.all([
        fetchMeetings(),
        fetchMetrics().catch(() => null),
      ]);
      setMeetings(list);
      if (metricsRes) setMetrics(metricsRes);

      if (list.length > 0) {
        const defaultId =
          inspectedMeetingId && list.some((m) => m.id === inspectedMeetingId)
            ? inspectedMeetingId
            : list[0].id;
        setInspectedMeetingId(defaultId);
        setIsLoadingDetail(true);
        try {
          const detail = await fetchMeetingDetail(defaultId);
          setDetailsCache((prev) => ({ ...prev, [defaultId]: detail }));
        } finally {
          setIsLoadingDetail(false);
        }
      } else {
        setInspectedMeetingId(null);
      }
    } catch (err) {
      setBackendError(
        err instanceof Error
          ? `Backend unreachable: ${err.message}`
          : "Unable to connect to Aura backend."
      );
    } finally {
      setIsLoadingMeetings(false);
    }
  }, [inspectedMeetingId]);

  useEffect(() => {
    void loadWorkspace();
    // Run once on initial mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSelectAllMeetings = () => {
    setScopeMeetingId(null);
  };

  const handleSelectMeeting = (meetingId: string) => {
    setScopeMeetingId(meetingId);
    setInspectedMeetingId(meetingId);
    setMobilePane("chat");
    void loadMeetingDetail(meetingId);
  };

  const handleOpenUpload = (tab: UploadModalTab) => {
    setUploadInitialTab(tab);
    setUploadModalOpen(true);
  };

  const handleIngested = async (detail: MeetingDetail) => {
    setDetailsCache((prev) => ({ ...prev, [detail.id]: detail }));
    setInspectedMeetingId(detail.id);
    setInspectorTab("transcript");

    if (detail.deduplicated) {
      setStatusNotice(
        `Deduplicated: "${detail.title}" matched an existing SHA-256 transcript (${detail.short_code}).`
      );
    } else {
      setStatusNotice(
        `Ingested ${detail.short_code} · "${detail.title}" (${detail.decisions.length} decisions, ${detail.action_items.length} action items).`
      );
    }

    try {
      const updated = await fetchMeetings();
      setMeetings(updated);
    } catch {
      // Keep optimistic detail if list refresh fails transiently.
    }
  };

  const handleDeleteMeeting = async (meetingId: string) => {
    await deleteMeeting(meetingId);
    const updated = meetings.filter((m) => m.id !== meetingId);
    setMeetings(updated);
    setDetailsCache((prev) => {
      const next = { ...prev };
      delete next[meetingId];
      return next;
    });
    if (scopeMeetingId === meetingId) {
      setScopeMeetingId(null);
    }
    if (inspectedMeetingId === meetingId) {
      const nextId = updated[0]?.id || null;
      setInspectedMeetingId(nextId);
      if (nextId) {
        void loadMeetingDetail(nextId);
      }
    }
  };

  const handleCitationClick = async (citation: Citation) => {
    setInspectedMeetingId(citation.meeting_id);
    setInspectorTab("transcript");
    setMobilePane("inspector");
    await loadMeetingDetail(citation.meeting_id);
    setHighlightedTurn({
      meetingId: citation.meeting_id,
      turnIndex: citation.turn_index >= 0 ? citation.turn_index : undefined,
      startSec: citation.start_sec,
      nonce: Date.now(),
    });
  };

  const handleJumpToChunk = async (chunk: RetrievedChunk) => {
    setInspectedMeetingId(chunk.meeting_id);
    setInspectorTab("transcript");
    setMobilePane("inspector");
    await loadMeetingDetail(chunk.meeting_id);
    setHighlightedTurn({
      meetingId: chunk.meeting_id,
      turnIndex: chunk.utterance_start_idx,
      startSec: chunk.start_sec,
      nonce: Date.now(),
    });
  };

  const handleJumpToTimestamp = (startSec: number) => {
    if (!inspectedMeetingId) return;
    setInspectorTab("transcript");
    setHighlightedTurn({
      meetingId: inspectedMeetingId,
      startSec,
      nonce: Date.now(),
    });
  };

  const handleStopStreaming = () => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setIsStreaming(false);
    setMessages((prev) =>
      prev.map((m) => (m.isStreaming ? { ...m, isStreaming: false } : m))
    );
  };

  const handleSendQuery = async (query: string) => {
    if (isStreaming) return;

    const currentScopeKey = `${scopeMeetingId ?? "all"}::${scopeSpeaker ?? "all"}`;
    const isFilteredScope = scopeMeetingId !== null || scopeSpeaker !== null;
    const history: ChatMessage[] = isFilteredScope
      ? []
      : messages
          .filter(
            (m) =>
              !m.error &&
              m.content.trim().length > 0 &&
              m.scopeKey === currentScopeKey
          )
          .slice(-8)
          .map((m) => ({ role: m.role, content: m.content }));

    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = `a-${Date.now() + 1}`;
    const nowIso = new Date().toISOString();

    setMessages((prev) => [
      ...prev,
      {
        id: userMsgId,
        role: "user",
        content: query,
        scopeKey: currentScopeKey,
        createdAt: nowIso,
      },
      {
        id: assistantMsgId,
        role: "assistant",
        content: "",
        isStreaming: true,
        scopeKey: currentScopeKey,
        createdAt: nowIso,
      },
    ]);

    const controller = new AbortController();
    abortControllerRef.current = controller;
    setIsStreaming(true);

    try {
      await streamChat(
        {
          query,
          meeting_id: scopeMeetingId,
          speaker: scopeSpeaker,
          history,
        },
        {
          onMeta: (meta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      queryMode: meta.query_mode,
                      groundedness: meta.groundedness,
                      citations: meta.citations,
                      retrievedChunks: meta.retrieved_chunks,
                    }
                  : m
              )
            );
          },
          onToken: (delta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, content: m.content + delta }
                  : m
              )
            );
          },
          onDone: (done) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      content: done.answer || m.content,
                      groundedness: done.groundedness,
                      citations: done.verified_citations,
                      unverifiedCitationsStripped:
                        done.unverified_citations_stripped,
                      trace: done.trace,
                      isStreaming: false,
                    }
                  : m
              )
            );
          },
          onError: (message) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      error: message,
                      isStreaming: false,
                    }
                  : m
              )
            );
          },
        },
        controller.signal
      );

      // Refresh metrics quietly after completed query
      fetchMetrics()
        .then((m) => setMetrics(m))
        .catch(() => undefined);
    } catch (err) {
      if ((err as Error)?.name !== "AbortError") {
        const errText =
          err instanceof Error
            ? err.message
            : "Streaming request failed. Check backend connection.";
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? {
                  ...m,
                  error: m.error || errText,
                  isStreaming: false,
                }
              : m
          )
        );
      }
    } finally {
      abortControllerRef.current = null;
      setIsStreaming(false);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId ? { ...m, isStreaming: false } : m
        )
      );
    }
  };

  const inspectedMeeting = inspectedMeetingId
    ? detailsCache[inspectedMeetingId] || null
    : null;

  return (
    <div className="h-screen w-screen overflow-hidden flex flex-col bg-slate-50">
      {/* Offline / Status Banner */}
      {backendError && (
        <div className="px-4 py-2 bg-rose-600 text-white text-xs flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <WifiOff className="w-4 h-4 shrink-0" />
            <span className="truncate font-medium">{backendError}</span>
          </div>
          <button
            type="button"
            onClick={() => void loadWorkspace()}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-white/15 hover:bg-white/25 font-medium shrink-0"
          >
            <RefreshCw className="w-3 h-3" />
            Retry
          </button>
        </div>
      )}

      {statusNotice && !backendError && (
        <div className="px-4 py-1.5 bg-teal-700 text-white text-xs flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <AlertCircle className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">{statusNotice}</span>
          </div>
          <button
            type="button"
            onClick={() => setStatusNotice(null)}
            className="text-white/80 hover:text-white text-[11px] font-medium shrink-0"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Mobile Pane Switcher (< lg) */}
      <div className="lg:hidden grid grid-cols-3 border-b border-white/60 bg-white/75 backdrop-blur-md shrink-0">
        {(
          [
            ["library", `Library (${meetings.length})`],
            ["chat", "Analyst Chat"],
            ["inspector", "Inspector"],
          ] as const
        ).map(([pane, label]) => (
          <button
            key={pane}
            type="button"
            onClick={() => setMobilePane(pane)}
            className={`py-2.5 text-xs font-semibold border-b-2 transition-colors ${
              mobilePane === pane
                ? "border-teal-600 text-teal-700"
                : "border-transparent text-slate-500"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* 3-Panel Glassmorphism Workbench */}
      <main className="flex-1 min-h-0 flex overflow-hidden lg:p-2.5 lg:gap-2.5">
        <div
          className={`${
            mobilePane === "library" ? "flex w-full" : "hidden"
          } lg:flex lg:w-auto h-full min-h-0`}
        >
          <MeetingSidebar
            meetings={meetings}
            isLoading={isLoadingMeetings}
            scopeMeetingId={scopeMeetingId}
            inspectedMeetingId={inspectedMeetingId}
            scopeSpeaker={scopeSpeaker}
            metrics={metrics}
            onSelectAllMeetings={handleSelectAllMeetings}
            onSelectMeeting={handleSelectMeeting}
            onSelectSpeaker={setScopeSpeaker}
            onOpenUpload={handleOpenUpload}
            onDeleteMeeting={handleDeleteMeeting}
          />
        </div>

        <div
          className={`${
            mobilePane === "chat" ? "flex" : "hidden"
          } lg:flex flex-1 min-w-0 h-full min-h-0`}
        >
          <ChatWorkbench
            meetings={meetings}
            scopeMeetingId={scopeMeetingId}
            scopeSpeaker={scopeSpeaker}
            messages={messages}
            isStreaming={isStreaming}
            onSendQuery={(q) => void handleSendQuery(q)}
            onStopStreaming={handleStopStreaming}
            onClearChat={() => setMessages([])}
            onClearScope={() => {
              setScopeMeetingId(null);
              setScopeSpeaker(null);
            }}
            onCitationClick={(cit) => void handleCitationClick(cit)}
            onJumpToChunk={(chunk) => void handleJumpToChunk(chunk)}
          />
        </div>

        <div
          className={`${
            mobilePane === "inspector" ? "flex w-full" : "hidden"
          } lg:flex lg:w-auto h-full min-h-0`}
        >
          <InspectorPanel
            meeting={inspectedMeeting}
            isLoading={isLoadingDetail}
            activeTab={inspectorTab}
            highlightedTurn={highlightedTurn}
            onTabChange={setInspectorTab}
            onJumpToTimestamp={handleJumpToTimestamp}
          />
        </div>
      </main>

      <UploadModal
        isOpen={uploadModalOpen}
        initialTab={uploadInitialTab}
        onClose={() => setUploadModalOpen(false)}
        onIngested={(detail) => void handleIngested(detail)}
      />
    </div>
  );
}
