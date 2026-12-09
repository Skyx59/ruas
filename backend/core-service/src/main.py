import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from src.config.database import initialize_database
from src.config.settings import Settings
from src.events import EventBus
from src.middleware.errors import ErrorResponse, register_error_handlers
from src.modules.billing.plans import SubscriptionPlans
from src.modules.billing.provider import MockQrisProvider
from src.modules.billing.router import router as billing_router
from src.modules.billing.service import BillingService
from src.modules.credibility.router import router as credibility_router
from src.modules.credibility.service import CredibilityService
from src.modules.environment.http import disabled_fetch, disabled_send, fetch_json, send_json
from src.modules.environment.open_meteo import OpenMeteoAdapter
from src.modules.environment.petabencana import PetaBencanaAdapter
from src.modules.environment.router import router as environment_router
from src.modules.identity.admin_router import router as admin_router
from src.modules.moderation.router import router as moderation_router
from src.modules.identity.api_keys import ApiClientRepository
from src.modules.identity.rate_limit import HashSlots, LoginLimiter, RegisterLimiter
from src.modules.identity.repository import UserRepository
from src.modules.identity.router import router as identity_router
from src.modules.identity.security import IdentitySecurity
from src.modules.identity.tokens import RefreshTokenRepository
from src.modules.road_conditions.incidents_router import router as incidents_router
from src.modules.road_conditions.repository import ReportRepository
from src.modules.road_conditions.photos import PhotoService
from src.modules.road_conditions.router import router as reports_router
from src.modules.road_conditions.service import RoadConditionService
from src.modules.route_recommendation.ors import OrsAdapter
from src.modules.route_recommendation.router import router as routes_router
from src.modules.route_recommendation.service import RouteService
from src.openapi_docs import API_DESCRIPTION
from src.routes.health import router as health_router

logger = logging.getLogger("ruas")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_environment()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logging.basicConfig(
            level=settings.log_level,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        logger.setLevel(settings.log_level)
        initialize_database(settings.db_path)
        logger.info("RUAS core service ready")
        yield

    app = FastAPI(
        title="RUAS Core Service",
        version="1.0.0",
        description=API_DESCRIPTION,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        redirect_slashes=False,
        lifespan=lifespan,
    )
    app.state.report_repository = ReportRepository(settings.db_path)
    app.state.user_repository = UserRepository(settings.db_path)
    app.state.refresh_token_repository = RefreshTokenRepository(settings.db_path)
    app.state.api_client_repository = ApiClientRepository(settings.db_path)
    app.state.identity_security = IdentitySecurity(
        bytes.fromhex(settings.jwt_secret.get_secret_value())
    )
    hash_slots = HashSlots()
    app.state.login_limiter = LoginLimiter(slots=hash_slots)
    app.state.register_limiter = RegisterLimiter(slots=hash_slots)
    app.state.event_bus = EventBus()
    app.state.credibility = CredibilityService(
        settings.db_path, settings.certification_guide_version, settings.certification_guide_url,
        app.state.event_bus,
    )
    app.state.standing_provider = app.state.credibility
    app.state.plan_provider = SubscriptionPlans(settings.db_path)
    app.state.billing = BillingService(
        settings.db_path, MockQrisProvider(),
        settings.payment_webhook_secret.get_secret_value() if settings.payment_webhook_secret else None,
        app.state.plan_provider, app.state.event_bus,
    )
    fetch = fetch_json if settings.external_sources_enabled else disabled_fetch
    app.state.open_meteo = OpenMeteoAdapter(settings.db_path, settings.open_meteo_base_url, fetch)
    app.state.flood_evidence = PetaBencanaAdapter(settings.db_path, settings.petabencana_base_url, fetch)
    app.state.road_conditions = RoadConditionService(
        settings.db_path, app.state.standing_provider, app.state.flood_evidence, app.state.event_bus
    )
    app.state.photos = PhotoService(settings.db_path, settings.photo_dir or settings.db_path.parent / "photos", app.state.road_conditions)
    app.state.ors = OrsAdapter(
        settings.db_path, settings.ors_base_url, settings.ors_geocode_base_url,
        settings.ors_api_key.get_secret_value() if settings.ors_api_key else None,
        send_json if settings.external_sources_enabled else disabled_send,
    )
    app.state.routes = RouteService(
        settings.db_path, app.state.ors, app.state.road_conditions, app.state.open_meteo,
        app.state.flood_evidence, app.state.plan_provider,
    )
    register_error_handlers(app)

    api = APIRouter(prefix="/api", responses={500: {"model": ErrorResponse}})
    api.include_router(health_router)
    api.include_router(identity_router)
    api.include_router(admin_router)
    api.include_router(moderation_router)
    api.include_router(reports_router, responses={422: {"model": ErrorResponse}})
    api.include_router(incidents_router)
    api.include_router(credibility_router)
    api.include_router(environment_router)
    api.include_router(routes_router)
    api.include_router(billing_router)
    app.include_router(api)
    return app
