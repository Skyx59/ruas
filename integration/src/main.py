import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from .core_client import CoreClient
from .errors import ErrorResponse, register_error_handlers
from .http import disabled_send, send_json
from .lumiseal import LumiSealAdapter
from .router import router
from .service import CertificationService
from .sessions import SessionStore
from .settings import Settings

logger = logging.getLogger("ruas.integration")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_environment()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
        logger.setLevel(settings.log_level)
        app.state.session_store.initialize()
        # Configuration gaps go to the operator log, not to the public health response.
        service: CertificationService = app.state.certifications
        if not service.lumiseal.base_url:
            logger.warning("LUMISEAL_BASE_URL is empty; certification sessions answer 503 CONTRACT_UNAVAILABLE")
        if not service.lumiseal.api_key:
            logger.warning("LUMISEAL_API_KEY is empty; certification sessions answer 503 CONTRACT_UNAVAILABLE")
        if not service.core.api_key:
            logger.warning("RUAS_INTEGRATION_API_KEY is empty; results cannot be forwarded to the core")
        logger.info("RUAS integration service ready")
        yield

    app = FastAPI(
        title="RUAS Integration Service",
        version="1.0.0",
        description="Reporter certification for RUAS: the reporter teaches the RUAS reporting guide to LumiSeal's AI student in a LumiSeal partner session, and LumiSeal's score is recorded in the RUAS core. Runs outside the STB.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        redirect_slashes=False,
        lifespan=lifespan,
    )
    send = send_json if settings.outbound_enabled else disabled_send
    app.state.session_store = SessionStore(settings.db_path)
    app.state.certifications = CertificationService(
        CoreClient(settings.core_base_url, settings.core_api_key.get_secret_value() if settings.core_api_key else None, send),
        LumiSealAdapter(settings.lumiseal_base_url,
                        settings.lumiseal_api_key.get_secret_value() if settings.lumiseal_api_key else None, send),
        app.state.session_store,
    )
    register_error_handlers(app)
    api = APIRouter(prefix="/api", responses={500: {"model": ErrorResponse}})
    api.include_router(router)
    app.include_router(api)
    return app
