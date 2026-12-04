"""Deepgram Nova-3 diarized Speech-to-Text adapter."""

import asyncio
from collections.abc import Sequence

import httpx

from app.core.security import sanitize_error_message
from app.domain.parser import format_timestamp

_MIN_AUDIO_BYTES = 64
_TRANSIENT_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


def parse_deepgram_keyterms(raw: str | Sequence[str] | None) -> tuple[str, ...]:
    """Parse comma-separated or sequence keyterms into deduplicated non-empty tokens."""
    if raw is None:
        return ()
    items = raw.split(",") if isinstance(raw, str) else list(raw)
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in items:
        tok = " ".join(str(item or "").split()).strip()
        if not tok:
            continue
        low = tok.lower()
        if low in seen:
            continue
        seen.add(low)
        cleaned.append(tok)
    return tuple(cleaned)


def _is_transient_http_error(exc: Exception) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in _TRANSIENT_STATUS_CODES
    return False


class DeepgramSTTProvider:
    """Transcribes meeting audio into speaker-labeled timestamped turns via Deepgram Nova-3."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "nova-3",
        language: str = "multi",
        keyterms: str | Sequence[str] = (),
    ) -> None:
        if not api_key.strip():
            raise ValueError("DEEPGRAM_API_KEY is required when STT_PROVIDER=deepgram.")
        self._api_key = api_key.strip()
        self._model = model
        self._language = language
        self._keyterms = parse_deepgram_keyterms(keyterms)
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=90.0)
        return self._client

    async def transcribe_audio(
        self, audio_bytes: bytes, filename: str, content_type: str
    ) -> str:
        if not audio_bytes:
            raise ValueError("Audio payload is empty.")
        if len(audio_bytes) < _MIN_AUDIO_BYTES:
            raise ValueError("Audio payload is too short to transcribe.")

        params: list[tuple[str, str]] = [
            ("model", self._model),
            ("smart_format", "true"),
            ("diarize", "true"),
            ("utterances", "true"),
            ("punctuate", "true"),
            ("language", self._language),
        ]
        for term in self._keyterms:
            params.append(("keyterm", term))

        headers = {
            "Authorization": f"Token {self._api_key}",
            "Content-Type": content_type or "application/octet-stream",
        }
        payload: dict | None = None
        last_exc: Exception | None = None
        client = self._get_client()
        for attempt in range(3):
            try:
                resp = await client.post(
                    "https://api.deepgram.com/v1/listen",
                    params=params,
                    headers=headers,
                    content=audio_bytes,
                )
                resp.raise_for_status()
                payload = resp.json()
                break
            except Exception as exc:
                last_exc = exc
                if attempt < 2 and _is_transient_http_error(exc):
                    await asyncio.sleep(0.8 * (2**attempt))
                    continue
                raise RuntimeError(
                    sanitize_error_message(f"Deepgram STT failed: {exc}", self._api_key)
                ) from exc

        if payload is None:
            raise RuntimeError(
                sanitize_error_message(f"Deepgram STT failed: {last_exc}", self._api_key)
            ) from last_exc

        utterances = payload.get("results", {}).get("utterances", [])
        lines: list[str] = []
        if utterances:
            for utt in utterances:
                start = format_timestamp(int(float(utt.get("start", 0.0))))
                speaker_idx = int(utt.get("speaker", 0)) + 1
                transcript = str(utt.get("transcript", "")).strip()
                if transcript:
                    lines.append(f"[{start}] Speaker {speaker_idx}: {transcript}")
        else:
            channels = payload.get("results", {}).get("channels", [])
            alt = channels[0]["alternatives"][0] if channels else {}
            transcript = str(alt.get("transcript", "")).strip()
            if transcript:
                lines.append(f"[00:00] Speaker 1: {transcript}")

        if not lines:
            raise ValueError("Deepgram returned an empty transcript.")
        return "\n".join(lines)
