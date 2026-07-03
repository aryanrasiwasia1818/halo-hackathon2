"""Halo application factory: providers, services, routers, static frontend."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api import routes_analyze, routes_demo, routes_health, routes_session
from .config import get_settings
from .providers.factory import build_scam_classifier, build_voice_detector
from .services.demo_player import DemoCallPlayer
from .services.fusion import RiskFusionEngine
from .services.session_manager import SessionManager

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("halo")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def create_app() -> FastAPI:
    """Build the FastAPI app with all services wired via the provider factory."""
    settings = get_settings()
    classifier = build_scam_classifier(settings)     # logs mock/real mode at startup
    detector = build_voice_detector(settings)        # logs mock/real mode at startup
    fusion = RiskFusionEngine()
    session_manager = SessionManager(classifier, detector, fusion)
    demo_player = DemoCallPlayer(session_manager)

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description="Real-time AI-scam & deepfake call bodyguard (detection only).",
    )
    app.state.settings = settings
    app.state.scam_classifier = classifier
    app.state.voice_detector = detector
    app.state.session_manager = session_manager
    app.state.demo_player = demo_player

    app.include_router(routes_health.router, prefix="/api")
    app.include_router(routes_session.router, prefix="/api")
    app.include_router(routes_analyze.router, prefix="/api")
    app.include_router(routes_demo.router, prefix="/api")

    # Frontend last so API routes take precedence.
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")

    logger.info(
        "Halo ready — classifier=%s, voice_detector=%s, port=%s",
        classifier.mode, detector.mode, settings.port,
    )
    return app


app = create_app()
