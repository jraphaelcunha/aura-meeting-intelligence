import type {
  ChatDonePayload,
  ChatMetaPayload,
  ChatRequest,
  MeetingDetail,
  MeetingListItem,
  MetricsSummary,
} from "./types";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function parseErrorResponse(res: Response): Promise<ApiError> {
  let detail = `Request failed with status ${res.status}`;
  try {
    const contentType = res.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      const body = (await res.json()) as {
        detail?: string | Array<{ loc?: unknown[]; msg?: string }>;
        message?: string;
      };
      if (typeof body.detail === "string") {
        detail = body.detail;
      } else if (Array.isArray(body.detail) && body.detail.length > 0) {
        detail = body.detail
          .map((item) => {
            const loc = Array.isArray(item.loc)
              ? item.loc.slice(1).join(".")
              : "";
            return loc ? `${loc}: ${item.msg || "Invalid value"}` : item.msg || "Invalid value";
          })
          .join("; ");
      } else if (typeof body.message === "string") {
        detail = body.message;
      }
    } else {
      const text = await res.text();
      if (text.trim()) {
        detail = text.trim();
      }
    }
  } catch {
    // Keep default status error message if response body cannot be parsed.
  }
  return new ApiError(res.status, detail);
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    cache: "no-store",
  });
  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
  return (await res.json()) as T;
}

export async function fetchMeetings(): Promise<MeetingListItem[]> {
  return requestJson<MeetingListItem[]>("/api/meetings");
}

export async function fetchMeetingDetail(id: string): Promise<MeetingDetail> {
  return requestJson<MeetingDetail>(`/api/meetings/${encodeURIComponent(id)}`);
}

export async function uploadTranscriptFile(
  file: File,
  title: string,
  meetingDate?: string
): Promise<MeetingDetail> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("title", title.trim());
  if (meetingDate && meetingDate.trim()) {
    formData.append("meeting_date", meetingDate.trim());
  }

  return requestJson<MeetingDetail>("/api/meetings", {
    method: "POST",
    body: formData,
  });
}

export async function pasteTranscript(
  title: string,
  meetingDate: string | undefined,
  rawTranscript: string
): Promise<MeetingDetail> {
  return requestJson<MeetingDetail>("/api/meetings", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      title: title.trim(),
      meeting_date: meetingDate && meetingDate.trim() ? meetingDate.trim() : null,
      raw_transcript: rawTranscript,
    }),
  });
}

export async function transcribeAudio(
  audioBlobOrFile: Blob | File,
  filename: string,
  title: string,
  meetingDate?: string
): Promise<MeetingDetail> {
  const formData = new FormData();
  formData.append("audio_file", audioBlobOrFile, filename);
  formData.append("title", title.trim());
  if (meetingDate && meetingDate.trim()) {
    formData.append("meeting_date", meetingDate.trim());
  }

  return requestJson<MeetingDetail>("/api/meetings/transcribe", {
    method: "POST",
    body: formData,
  });
}

export async function deleteMeeting(id: string): Promise<void> {
  const res = await fetch(
    `${API_BASE_URL}/api/meetings/${encodeURIComponent(id)}`,
    {
      method: "DELETE",
    }
  );
  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
}

export function getExportUrl(
  meetingId: string,
  format: "md" | "json"
): string {
  return `${API_BASE_URL}/api/meetings/${encodeURIComponent(meetingId)}/export?format=${format}`;
}

export async function fetchMetrics(): Promise<MetricsSummary> {
  return requestJson<MetricsSummary>("/api/metrics");
}

export interface StreamChatCallbacks {
  onMeta?: (meta: ChatMetaPayload) => void;
  onToken?: (delta: string) => void;
  onDone?: (done: ChatDonePayload) => void;
  onError?: (message: string) => void;
}

function dispatchSseBlock(
  rawBlock: string,
  callbacks: StreamChatCallbacks
): void {
  const normalized = rawBlock.replace(/\r\n/g, "\n").trim();
  if (!normalized) return;

  let eventName = "message";
  const dataLines: string[] = [];

  for (const line of normalized.split("\n")) {
    if (line.startsWith(":")) {
      continue;
    }
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) return;
  const rawData = dataLines.join("\n");

  let parsed: unknown;
  try {
    parsed = JSON.parse(rawData);
  } catch {
    if (eventName === "error") {
      callbacks.onError?.(rawData);
    }
    return;
  }

  switch (eventName) {
    case "meta":
      callbacks.onMeta?.(parsed as ChatMetaPayload);
      break;
    case "token": {
      const tokenPayload = parsed as { delta?: string };
      if (typeof tokenPayload.delta === "string") {
        callbacks.onToken?.(tokenPayload.delta);
      }
      break;
    }
    case "done":
      callbacks.onDone?.(parsed as ChatDonePayload);
      break;
    case "error": {
      const errPayload = parsed as { message?: string };
      callbacks.onError?.(
        errPayload.message || "Streaming error occurred while generating answer."
      );
      break;
    }
    default:
      break;
  }
}

export async function streamChat(
  request: ChatRequest,
  callbacks: StreamChatCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(request),
    signal,
  });

  if (!res.ok) {
    const apiError = await parseErrorResponse(res);
    callbacks.onError?.(apiError.detail);
    throw apiError;
  }

  if (!res.body) {
    const msg = "Empty response stream from backend.";
    callbacks.onError?.(msg);
    throw new Error(msg);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = buffer.replace(/\r\n/g, "\n");

      let boundaryIdx = buffer.indexOf("\n\n");
      while (boundaryIdx !== -1) {
        const block = buffer.slice(0, boundaryIdx);
        buffer = buffer.slice(boundaryIdx + 2);
        dispatchSseBlock(block, callbacks);
        boundaryIdx = buffer.indexOf("\n\n");
      }
    }

    buffer += decoder.decode();
    buffer = buffer.replace(/\r\n/g, "\n");
    if (buffer.trim()) {
      for (const block of buffer.split("\n\n")) {
        dispatchSseBlock(block, callbacks);
      }
    }
  } finally {
    reader.releaseLock();
  }
}
