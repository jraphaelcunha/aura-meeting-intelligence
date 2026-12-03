"""Deepgram Nova-3 diarized Speech-to-Text adapter."""

import httpx

from app.core.security import sanitize_error_message
from app.domain.parser import format_timestamp


class DeepgramSTTProvider:
    """Transcribes meeting audio into speaker-labeled timestamped turns via Deepgram Nova-3."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "nova-3",
        language: str = "multi",
    ) -> None:
        if not api_key.strip():
            raise ValueError("DEEPGRAM_API_KEY is required when STT_PROVIDER=deepgram.")
        self._api_key = api_key.strip()
        self._model = model
        self._language = language

    async def transcribe_audio(
        self, audio_bytes: bytes, filename: str, content_type: str
    ) -> str:
        if not audio_bytes:
            raise ValueError("Audio payload is empty.")

        params = {
            "model": self._model,
            "smart_format": "true",
            "diarize": "true",
            "utterances": "true",
            "punctuate": "true",
            "language": self._language,
        }
        headers = {
            "Authorization": f"Token {self._api_key}",
            "Content-Type": content_type or "application/octet-stream",
        }
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                resp = await client.post(
                    "https://api.deepgram.com/v1/listen",
                    params=params,
                    headers=headers,
                    content=audio_bytes,
                )
                resp.raise_for_status()
                payload = resp.json()
        except Exception as exc:
            raise RuntimeError(sanitize_error_message(f"Deepgram STT failed: {exc}")) from exc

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
