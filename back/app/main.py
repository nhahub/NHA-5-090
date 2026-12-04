"""GEM Backend FastAPI Application entry point."""
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.auth import auth_test_router, router as auth_router
from app.api.chat import router as chat_router
from app.api.content import router as content_router
from app.api.me import me_test_router, router as me_router
from app.api.middleware import LoggingMiddleware
from app.api.places import router as places_router
from app.api.speech import router as speech_router
from app.api.tours import router as tours_router
from app.config import settings
from app.contracts.chat import ErrorBody, ErrorResponse
from app.logging import ChatTraceEvent, setup_logging, write_chat_trace


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    setup_logging(level="DEBUG" if settings.debug else "INFO")

    app = FastAPI(
        title=settings.app_name,
        debug=settings.debug,
    )

    # Register middleware
    app.add_middleware(LoggingMiddleware)

    @app.exception_handler(RequestValidationError)
    async def chat_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        """Keep malformed UC-05 requests within its documented error envelope."""
        if request.url.path != "/api/v1/chat":
            return JSONResponse(status_code=422, content={"detail": exc.errors()})

        body = exc.body if isinstance(exc.body, dict) else {}
        trace_id = uuid4()
        try:
            request_id = UUID(str(body.get("request_id")))
        except (TypeError, ValueError, AttributeError):
            request_id = None
        message = body.get("message")
        write_chat_trace(
            ChatTraceEvent(
                request_id=str(request_id) if request_id else "unavailable",
                trace_id=str(trace_id),
                input_kind=body.get("input_kind") if isinstance(body.get("input_kind"), str) else "text",
                message_length=len(message) if isinstance(message, str) else 0,
                plan=(),
                guard_decision=None,
                guard_reason_code=None,
                status=None,
                error_code="invalid_input",
            )
        )
        return JSONResponse(
            status_code=422,
            content=ErrorResponse(
                request_id=request_id,
                trace_id=trace_id,
                error=ErrorBody(
                    code="invalid_input",
                    message="Request contains missing or invalid fields.",
                ),
            ).model_dump(mode="json"),
        )

    # Register API routers
    app.include_router(chat_router)
    app.include_router(places_router)
    app.include_router(content_router)
    app.include_router(tours_router)
    app.include_router(auth_router)
    app.include_router(me_router)
    if settings.uc11_test_mode:
        settings.validate_uc11_test_mode()
        app.include_router(auth_test_router)
        app.include_router(me_test_router)
    app.include_router(speech_router)

    coco_test_dir = Path(__file__).resolve().parents[2] / "data" / "Grand Egyptian Museum Augment.coco" / "test"
    if coco_test_dir.is_dir():
        app.mount("/api/v1/artefact-images", StaticFiles(directory=str(coco_test_dir)), name="artefact-images")

    @app.get("/")
    async def root() -> dict[str, str]:
        """Root endpoint placeholder."""
        return {"message": "GEM Backend API is running"}

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Basic application health check."""
        return {"status": "ok"}

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
