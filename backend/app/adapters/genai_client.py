"""Shared Google GenAI SDK client factory supporting Vertex AI Express Mode & Developer API."""

from typing import Literal

from google import genai

VertexAIMode = Literal["auto", "true", "false"]


def should_use_vertexai(api_key: str, mode: VertexAIMode = "auto") -> bool:
    """Resolve whether to route requests through Vertex AI Express Mode."""
    if mode == "true":
        return True
    if mode == "false":
        return False
    return api_key.strip().startswith("AQ.")


def build_genai_client(api_key: str, *, vertexai_mode: VertexAIMode = "auto") -> genai.Client:
    """Instantiate google.genai.Client cleanly for Vertex AI Express or Gemini Developer API."""
    cleaned = api_key.strip()
    if should_use_vertexai(cleaned, vertexai_mode):
        return genai.Client(vertexai=True, api_key=cleaned)
    return genai.Client(vertexai=False, api_key=cleaned)
