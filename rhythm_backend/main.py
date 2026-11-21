import logging
from dataclasses import replace
from threading import BoundedSemaphore

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import Settings
from .errors import ProcessingError
from .models import Beatmap, BeatmapRequest, ErrorResponse
from .service import generate_beatmap

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="Rhythm Backend", version="0.1.0")
    capacity = BoundedSemaphore(1)
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["POST", "GET"], allow_headers=["Content-Type"])

    @app.exception_handler(ProcessingError)
    async def processing_error(request: Request, exc: ProcessingError):
        logger.warning("Processing error: %s", exc.code, exc_info=True)
        return JSONResponse(status_code=exc.status, content={"error": {"code": exc.code, "message": exc.message}})

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/v1/beatmaps", response_model=Beatmap, responses={code: {"model": ErrorResponse} for code in (422, 502, 503, 504)})
    def beatmaps(body: BeatmapRequest):
        if not capacity.acquire(blocking=False):
            raise ProcessingError("busy", "The server is processing another video. Retry shortly.", 503)
        try:
            request_settings = replace(
                settings,
                min_note_gap_seconds=body.min_note_gap_seconds if body.min_note_gap_seconds is not None else settings.min_note_gap_seconds,
                selection_mode=body.selection_mode,
                classic_tuning=body.classic_tuning,
                adaptive_tuning=body.adaptive_tuning,
            )
            return generate_beatmap(body.video_id, request_settings)
        finally:
            capacity.release()

    return app


app = create_app()
