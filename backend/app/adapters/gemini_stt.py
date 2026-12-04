"""Gemini Multimodal Audio STT fallback adapter."""

from google.genai import types

from app.adapters.genai_client import VertexAIMode, build_genai_client
from app.core.security import sanitize_error_message

_MIN_AUDIO_BYTES = 64


class GeminiSTTProvider:
    """Fallback Voice-to-Transcript provider using Gemini multimodal audio understanding."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-3.5-flash",
        vertexai_mode: VertexAIMode = "auto",
    ) -> None:
        if not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required for Gemini audio transcription.")
        self._api_key = api_key.strip()
        self._client = build_genai_client(self._api_key, vertexai_mode=vertexai_mode)
        self._model = model

    async def transcribe_audio(
        self, audio_bytes: bytes, filename: str, content_type: str
    ) -> str:
        if not audio_bytes:
            raise ValueError("Audio payload is empty.")
        if len(audio_bytes) < _MIN_AUDIO_BYTES:
            raise ValueError("Audio payload is too short to transcribe.")

        mime = content_type if content_type and content_type.startswith("audio/") else "audio/wav"
        prompt = (
            "Transcribe this meeting or voice debrief verbatim into timestamped speaker turns.\n"
            "Output ONLY lines in the exact format:\n"
            "[MM:SS] Speaker 1: <spoken text>\n"
            "Identify distinct speakers (Speaker 1, Speaker 2, or named speakers if stated). "
            "Do not add markdown code fences or commentary."
        )
        try:
            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type=mime),
                    prompt,
                ],
                config=types.GenerateContentConfig(temperature=0.0),
            )
        except Exception as exc:
            raise RuntimeError(
                sanitize_error_message(f"Gemini STT failed: {exc}", self._api_key)
            ) from exc

        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise ValueError("Gemini audio transcription returned empty output.")
        return text
