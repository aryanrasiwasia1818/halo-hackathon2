"""FastAPI dependency-injection helpers (services live on app.state)."""
from __future__ import annotations

from fastapi import Request

from ..config import Settings
from ..providers.base import SyntheticVoiceDetector
from ..services.demo_player import DemoCallPlayer
from ..services.session_manager import SessionManager


def get_settings_dep(request: Request) -> Settings:
    """Resolve the settings object."""
    return request.app.state.settings


def get_session_manager(request: Request) -> SessionManager:
    """Resolve the shared SessionManager."""
    return request.app.state.session_manager


def get_voice_detector(request: Request) -> SyntheticVoiceDetector:
    """Resolve the synthetic-voice detector provider."""
    return request.app.state.voice_detector


def get_demo_player(request: Request) -> DemoCallPlayer:
    """Resolve the demo call player."""
    return request.app.state.demo_player
