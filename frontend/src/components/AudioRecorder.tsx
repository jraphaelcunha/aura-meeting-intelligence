"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2, Mic, RotateCcw, Square, UploadCloud } from "lucide-react";
import { ApiError, transcribeAudio } from "@/lib/api";
import type { MeetingDetail } from "@/lib/types";

interface AudioRecorderProps {
  title: string;
  meetingDate: string;
  disabled?: boolean;
  onSuccess: (meeting: MeetingDetail) => void;
  onError: (message: string) => void;
}

function formatTimer(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function AudioRecorder({
  title,
  meetingDate,
  disabled = false,
  onSuccess,
  onError,
}: AudioRecorderProps) {
  const [isRecording, setIsRecording] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [mimeType, setMimeType] = useState("audio/webm");

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
      }
      if (audioUrl) {
        URL.revokeObjectURL(audioUrl);
      }
    };
  }, [audioUrl]);

  const stopStream = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };

  const handleStartRecording = async () => {
    onError("");
    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices ||
      !navigator.mediaDevices.getUserMedia
    ) {
      onError(
        "Microphone recording is unavailable in this browser context. Please upload an audio file instead."
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const preferredTypes = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/mp4",
      ];
      const chosenMime =
        preferredTypes.find((type) => MediaRecorder.isTypeSupported(type)) ||
        "";

      const recorder = chosenMime
        ? new MediaRecorder(stream, { mimeType: chosenMime })
        : new MediaRecorder(stream);

      setMimeType(recorder.mimeType || chosenMime || "audio/webm");
      chunksRef.current = [];

      recorder.ondataavailable = (event: BlobEvent) => {
        if (event.data && event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.onstop = () => {
        const finalMime = recorder.mimeType || chosenMime || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: finalMime });
        if (audioUrl) URL.revokeObjectURL(audioUrl);
        const url = URL.createObjectURL(blob);
        setRecordedBlob(blob);
        setAudioUrl(url);
        stopStream();
      };

      mediaRecorderRef.current = recorder;
      recorder.start(250);
      setRecordedBlob(null);
      setElapsedSec(0);
      setIsRecording(true);

      timerRef.current = setInterval(() => {
        setElapsedSec((prev) => prev + 1);
      }, 1000);
    } catch (err) {
      stopStream();
      setIsRecording(false);
      onError(
        err instanceof Error
          ? `Microphone permission or access error: ${err.message}`
          : "Unable to access microphone."
      );
    }
  };

  const handleStopRecording = () => {
    if (
      mediaRecorderRef.current &&
      mediaRecorderRef.current.state !== "inactive"
    ) {
      mediaRecorderRef.current.stop();
    }
    setIsRecording(false);
  };

  const handleReset = () => {
    if (audioUrl) URL.revokeObjectURL(audioUrl);
    setAudioUrl(null);
    setRecordedBlob(null);
    setElapsedSec(0);
    onError("");
  };

  const handleSubmitRecording = async () => {
    if (!recordedBlob) return;
    const effectiveTitle =
      title.trim() ||
      `Live Mic Debrief (${new Date().toISOString().slice(0, 10)})`;

    setIsSubmitting(true);
    onError("");
    try {
      const ext = mimeType.includes("mp4") ? "m4a" : "webm";
      const filename = `mic-recording-${Date.now()}.${ext}`;
      const result = await transcribeAudio(
        recordedBlob,
        filename,
        effectiveTitle,
        meetingDate
      );
      onSuccess(result);
    } catch (err) {
      if (err instanceof ApiError) {
        onError(err.detail);
      } else if (err instanceof Error) {
        onError(err.message);
      } else {
        onError("Failed to transcribe recorded audio.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="rounded-xl glass-card p-4 space-y-3">
      <div className="flex items-center justify-between">
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-800">
            Live Browser Microphone
          </h4>
          <p className="text-xs text-slate-600 mt-0.5">
            Record a debrief directly and send it to the diarized STT pipeline.
          </p>
        </div>
        <div
          className={`px-2.5 py-1 rounded-full font-mono text-xs font-semibold border backdrop-blur-sm shadow-sm ${
            isRecording
              ? "bg-rose-50/90 text-rose-700 border-rose-200/90 animate-pulse"
              : "bg-white/80 text-slate-800 border-white/90"
          }`}
        >
          {isRecording ? `REC ${formatTimer(elapsedSec)}` : formatTimer(elapsedSec)}
        </div>
      </div>

      {!recordedBlob ? (
        <div className="flex items-center gap-2">
          {!isRecording ? (
            <button
              type="button"
              disabled={disabled || isSubmitting}
              onClick={handleStartRecording}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-teal-600 text-white text-xs font-medium hover:bg-teal-700 shadow-sm shadow-teal-900/10 disabled:opacity-50 transition-colors"
            >
              <Mic className="w-4 h-4" />
              Start Recording
            </button>
          ) : (
            <button
              type="button"
              onClick={handleStopRecording}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-rose-600 text-white text-xs font-medium hover:bg-rose-700 shadow-sm shadow-rose-900/10 transition-colors"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
              Stop Recording
            </button>
          )}
          <span className="text-[11px] text-slate-600">
            {isRecording
              ? "Speak clearly. Click Stop when finished."
              : "Supports speaker-labeled diarization via Deepgram / Gemini."}
          </span>
        </div>
      ) : (
        <div className="space-y-3">
          {audioUrl && (
            <audio
              controls
              src={audioUrl}
              className="w-full h-9 rounded-md"
            />
          )}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] font-mono text-slate-600">
              Captured {(recordedBlob.size / 1024).toFixed(1)} KB ({formatTimer(elapsedSec)})
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={isSubmitting}
                onClick={handleReset}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200/90 bg-white/75 backdrop-blur-sm text-slate-700 text-xs font-medium hover:bg-white/95 shadow-sm disabled:opacity-50 transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Re-record
              </button>
              <button
                type="button"
                disabled={disabled || isSubmitting}
                onClick={handleSubmitRecording}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-teal-600 text-white text-xs font-medium hover:bg-teal-700 shadow-sm shadow-teal-900/10 disabled:opacity-50 transition-colors"
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    Transcribing & Indexing...
                  </>
                ) : (
                  <>
                    <UploadCloud className="w-3.5 h-3.5" />
                    Transcribe & Ingest
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
