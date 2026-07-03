"""Application configuration loaded from environment variables (.env supported)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings for Halo.

    All values come from environment variables (a local ``.env`` file is
    loaded automatically). Halo runs fully offline with zero keys set:
    every provider falls back to its mock implementation.
    """

    app_name: str = "Halo"
    version: str = "1.0.0"
    port: int = 8002
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    voice_detector_url: str = ""

    @property
    def has_openai(self) -> bool:
        """True when a real LLM scam-intent classifier can be used."""
        return bool(self.openai_api_key)

    @property
    def has_voice_api(self) -> bool:
        """True when an external synthetic-voice detector endpoint is configured."""
        return bool(self.voice_detector_url)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Build (and cache) the settings object from the environment."""
    load_dotenv()
    return Settings(
        port=int(os.getenv("PORT", "8002")),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        voice_detector_url=os.getenv("VOICE_DETECTOR_URL", "").strip(),
    )
