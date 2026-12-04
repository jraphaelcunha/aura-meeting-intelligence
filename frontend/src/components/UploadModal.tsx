"use client";

import { useEffect, useState } from "react";
import {
  AlertCircle,
  FileAudio,
  FileText,
  Loader2,
  Mic,
  Upload,
  X,
} from "lucide-react";
import {
  ApiError,
  pasteTranscript,
  transcribeAudio,
  uploadTranscriptFile,
} from "@/lib/api";
import type { MeetingDetail } from "@/lib/types";
import { AudioRecorder } from "./AudioRecorder";

export type UploadModalTab = "transcript" | "audio";

interface UploadModalProps {
  isOpen: boolean;
  initialTab: UploadModalTab;
  onClose: () => void;
  onIngested: (meeting: MeetingDetail) => void;
}

const MAX_AUDIO_BYTES = 25 * 1024 * 1024;

function stripExtension(filename: string): string {
  return filename.replace(/\.[^/.]+$/, "").replace(/[_-]+/g, " ").trim();
}

export function UploadModal({
  isOpen,
  initialTab,
  onClose,
  onIngested,
}: UploadModalProps) {
  const [activeTab, setActiveTab] = useState<UploadModalTab>(initialTab);
  const [transcriptMode, setTranscriptMode] = useState<"file" | "paste">("file");

  const [title, setTitle] = useState("");
  const [meetingDate, setMeetingDate] = useState(
    new Date().toISOString().slice(0, 10)
  );
  const [transcriptFile, setTranscriptFile] = useState<File | null>(null);
  const [rawTranscript, setRawTranscript] = useState("");
  const [audioFile, setAudioFile] = useState<File | null>(null);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    if (isOpen) {
      setActiveTab(initialTab);
      setErrorMsg("");
    }
  }, [isOpen, initialTab]);

  if (!isOpen) return null;

  const resetAndClose = () => {
    if (isSubmitting) return;
    setErrorMsg("");
    onClose();
  };

  const handleTranscriptSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg("");

    if (transcriptMode === "file") {
      if (!transcriptFile) {
        setErrorMsg("Please select a .txt, .md, .vtt, or .srt transcript file.");
        return;
      }
      const effectiveTitle = title.trim() || stripExtension(transcriptFile.name);
      if (!effectiveTitle) {
        setErrorMsg("Please enter a meeting title.");
        return;
      }

      setIsSubmitting(true);
      try {
        const meeting = await uploadTranscriptFile(
          transcriptFile,
          effectiveTitle,
          meetingDate
        );
        onIngested(meeting);
        setTranscriptFile(null);
        setTitle("");
        onClose();
      } catch (err) {
        setErrorMsg(
          err instanceof ApiError
            ? err.detail
            : err instanceof Error
              ? err.message
              : "Failed to upload transcript."
        );
      } finally {
        setIsSubmitting(false);
      }
    } else {
      if (!title.trim()) {
        setErrorMsg("Please enter a meeting title.");
        return;
      }
      if (!rawTranscript.trim()) {
        setErrorMsg("Please paste timestamped speaker-labeled transcript text.");
        return;
      }

      setIsSubmitting(true);
      try {
        const meeting = await pasteTranscript(
          title,
          meetingDate,
          rawTranscript
        );
        onIngested(meeting);
        setRawTranscript("");
        setTitle("");
        onClose();
      } catch (err) {
        setErrorMsg(
          err instanceof ApiError
            ? err.detail
            : err instanceof Error
              ? err.message
              : "Failed to ingest transcript."
        );
      } finally {
        setIsSubmitting(false);
      }
    }
  };

  const handleAudioFileSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg("");

    if (!audioFile) {
      setErrorMsg("Please select an audio file (.mp3, .wav, .m4a, .webm).");
      return;
    }
    if (audioFile.size > MAX_AUDIO_BYTES) {
      setErrorMsg("Audio file exceeds the 25 MB upload limit.");
      return;
    }

    const effectiveTitle = title.trim() || stripExtension(audioFile.name);
    if (!effectiveTitle) {
      setErrorMsg("Please enter a meeting title.");
      return;
    }

    setIsSubmitting(true);
    try {
      const meeting = await transcribeAudio(
        audioFile,
        audioFile.name,
        effectiveTitle,
        meetingDate
      );
      onIngested(meeting);
      setAudioFile(null);
      setTitle("");
      onClose();
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
            ? err.message
            : "Failed to transcribe audio file."
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 backdrop-blur-md p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="upload-modal-title"
    >
      <div className="w-full max-w-xl rounded-2xl glass-panel ring-1 ring-white/60 shadow-[0_24px_64px_-16px_rgba(15,23,42,0.22),inset_0_1px_0_rgba(255,255,255,0.9)] overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200/70 bg-white/45 backdrop-blur-sm">
          <div>
            <h2
              id="upload-modal-title"
              className="text-sm font-semibold text-slate-900"
            >
              Ingest Meeting Transcript or Audio
            </h2>
            <p className="text-xs text-slate-600 mt-0.5">
              Normalizes speaker turns, scans PII/PHI, extracts artifacts, and
              indexes hybrid vectors.
            </p>
          </div>
          <button
            type="button"
            onClick={resetAndClose}
            disabled={isSubmitting}
            className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-white/70 transition-colors"
            aria-label="Close modal"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Dual Tabs */}
        <div className="grid grid-cols-2 border-b border-slate-200/70 bg-white/30">
          <button
            type="button"
            onClick={() => {
              setActiveTab("transcript");
              setErrorMsg("");
            }}
            className={`flex items-center justify-center gap-2 py-2.5 text-xs font-semibold border-b-2 transition-colors ${
              activeTab === "transcript"
                ? "border-teal-600 text-teal-800 bg-white/75 shadow-[inset_0_1px_0_rgba(255,255,255,0.9)]"
                : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-white/40"
            }`}
          >
            <FileText className="w-4 h-4" />
            Transcript (.txt / .vtt / .srt)
          </button>
          <button
            type="button"
            onClick={() => {
              setActiveTab("audio");
              setErrorMsg("");
            }}
            className={`flex items-center justify-center gap-2 py-2.5 text-xs font-semibold border-b-2 transition-colors ${
              activeTab === "audio"
                ? "border-teal-600 text-teal-800 bg-white/75 shadow-[inset_0_1px_0_rgba(255,255,255,0.9)]"
                : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-white/40"
            }`}
          >
            <Mic className="w-4 h-4" />
            Audio Upload / Live Mic
          </button>
        </div>

        <div className="p-5 space-y-4 max-h-[78vh] overflow-y-auto clinical-scroll">
          {errorMsg && (
            <div className="flex items-start gap-2.5 rounded-xl border border-rose-200/80 bg-rose-50/85 backdrop-blur-sm p-3 text-xs text-rose-900 shadow-sm">
              <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <div className="space-y-0.5">
                <div className="font-semibold">Validation or Ingestion Error</div>
                <div className="leading-relaxed">{errorMsg}</div>
              </div>
            </div>
          )}

          {/* Shared Metadata */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Meeting Title
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., ONCO-204 Weekly Site Readiness"
                className="w-full rounded-lg border border-slate-200/90 bg-white/75 backdrop-blur-sm px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 shadow-[inset_0_1px_2px_rgba(15,23,42,0.04)] focus:bg-white/95 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Meeting Date
              </label>
              <input
                type="date"
                value={meetingDate}
                onChange={(e) => setMeetingDate(e.target.value)}
                className="w-full rounded-lg border border-slate-200/90 bg-white/75 backdrop-blur-sm px-3 py-2 text-xs text-slate-900 shadow-[inset_0_1px_2px_rgba(15,23,42,0.04)] focus:bg-white/95 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
              />
            </div>
          </div>

          {activeTab === "transcript" ? (
            <form onSubmit={handleTranscriptSubmit} className="space-y-4">
              <div className="inline-flex rounded-lg border border-white/80 bg-slate-100/70 backdrop-blur-sm p-0.5 text-xs shadow-inner">
                <button
                  type="button"
                  onClick={() => setTranscriptMode("file")}
                  className={`px-3 py-1 rounded-md font-medium transition-colors ${
                    transcriptMode === "file"
                      ? "bg-white/90 text-slate-900 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Upload File
                </button>
                <button
                  type="button"
                  onClick={() => setTranscriptMode("paste")}
                  className={`px-3 py-1 rounded-md font-medium transition-colors ${
                    transcriptMode === "paste"
                      ? "bg-white/90 text-slate-900 shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Paste Raw Text
                </button>
              </div>

              {transcriptMode === "file" ? (
                <label className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300/80 bg-white/50 backdrop-blur-sm hover:bg-white/75 hover:border-teal-400/80 shadow-[inset_0_1px_0_rgba(255,255,255,0.8)] px-4 py-7 cursor-pointer transition-colors">
                  <Upload className="w-6 h-6 text-teal-600 mb-2" />
                  <span className="text-xs font-semibold text-slate-800">
                    {transcriptFile
                      ? transcriptFile.name
                      : "Click to select transcript file"}
                  </span>
                  <span className="text-[11px] text-slate-500 mt-1">
                    Supports .txt, .md, .vtt, .srt with speaker labels &
                    timestamps
                  </span>
                  <input
                    type="file"
                    accept=".txt,.md,.vtt,.srt,text/plain,text/vtt"
                    className="hidden"
                    onChange={(e) => {
                      const file = e.target.files?.[0] || null;
                      setTranscriptFile(file);
                      if (file && !title.trim()) {
                        setTitle(stripExtension(file.name));
                      }
                    }}
                  />
                </label>
              ) : (
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="text-xs font-medium text-slate-700">
                      Timestamped Transcript
                    </label>
                    <span className="font-mono text-[10px] text-slate-500">
                      [00:12] Speaker: utterance...
                    </span>
                  </div>
                  <textarea
                    rows={7}
                    value={rawTranscript}
                    onChange={(e) => setRawTranscript(e.target.value)}
                    placeholder={`[00:05] Dr. Elena Vance: Welcome everyone to the ONCO-204 sync.\n[00:24] Marcus Chen: FHIR R4 ingestion latency is 180ms p95.`}
                    className="w-full rounded-xl border border-slate-200/90 bg-white/75 backdrop-blur-sm p-3 font-mono text-xs text-slate-900 placeholder:text-slate-400 shadow-[inset_0_1px_2px_rgba(15,23,42,0.04)] focus:bg-white/95 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
                  />
                </div>
              )}

              <div className="flex items-center justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={resetAndClose}
                  disabled={isSubmitting}
                  className="px-3.5 py-2 rounded-lg border border-slate-200/90 bg-white/75 backdrop-blur-sm text-xs font-medium text-slate-700 hover:bg-white/95 shadow-sm transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 text-white text-xs font-medium hover:bg-teal-700 shadow-sm shadow-teal-900/10 disabled:opacity-50 transition-colors"
                >
                  {isSubmitting ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      Parsing & Extracting...
                    </>
                  ) : (
                    <>
                      <Upload className="w-3.5 h-3.5" />
                      Ingest Transcript
                    </>
                  )}
                </button>
              </div>
            </form>
          ) : (
            <div className="space-y-4">
              <AudioRecorder
                title={title}
                meetingDate={meetingDate}
                disabled={isSubmitting}
                onError={setErrorMsg}
                onSuccess={(meeting) => {
                  onIngested(meeting);
                  setTitle("");
                  onClose();
                }}
              />

              <div className="relative flex items-center py-1">
                <div className="flex-grow border-t border-slate-200/80" />
                <span className="mx-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Or Upload Audio File
                </span>
                <div className="flex-grow border-t border-slate-200/80" />
              </div>

              <form onSubmit={handleAudioFileSubmit} className="space-y-3">
                <label className="flex items-center justify-between gap-3 rounded-xl border border-dashed border-slate-300/80 bg-white/50 backdrop-blur-sm hover:bg-white/75 hover:border-teal-400/80 shadow-[inset_0_1px_0_rgba(255,255,255,0.8)] px-4 py-4 cursor-pointer transition-colors">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="p-2 rounded-lg bg-teal-50/90 border border-teal-200/80 text-teal-700 shrink-0 shadow-xs">
                      <FileAudio className="w-4 h-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-slate-800 truncate">
                        {audioFile
                          ? audioFile.name
                          : "Choose .mp3, .wav, .m4a, or .webm file"}
                      </div>
                      <div className="text-[11px] text-slate-600">
                        Max 25 MB • Diarized via Deepgram Nova-3 / Gemini Audio
                      </div>
                    </div>
                  </div>
                  <span className="px-2.5 py-1 rounded-md border border-slate-200/90 bg-white/85 text-[11px] font-medium text-slate-700 shadow-sm shrink-0">
                    Browse
                  </span>
                  <input
                    type="file"
                    accept=".mp3,.wav,.m4a,.webm,audio/*"
                    className="hidden"
                    onChange={(e) => {
                      const file = e.target.files?.[0] || null;
                      setAudioFile(file);
                      if (file && !title.trim()) {
                        setTitle(stripExtension(file.name));
                      }
                    }}
                  />
                </label>

                <div className="flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={resetAndClose}
                    disabled={isSubmitting}
                    className="px-3.5 py-2 rounded-lg border border-slate-200/90 bg-white/75 backdrop-blur-sm text-xs font-medium text-slate-700 hover:bg-white/95 shadow-sm transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isSubmitting || !audioFile}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 text-white text-xs font-medium hover:bg-teal-700 shadow-sm shadow-teal-900/10 disabled:opacity-50 transition-colors"
                  >
                    {isSubmitting ? (
                      <>
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        Transcribing...
                      </>
                    ) : (
                      <>
                        <FileAudio className="w-3.5 h-3.5" />
                        Transcribe Audio File
                      </>
                    )}
                  </button>
                </div>
              </form>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
