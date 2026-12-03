from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from app.api.v1.routes.health import router as health_router
from app.api.v1.routes.prices import router as prices_router
from app.core.config import Settings
from app.db.database import Database


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
) -> FastAPI:
    application_settings = settings or Settings()
    owns_database = database is None
    application_database = database or Database(application_settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        if owns_database:
            await application_database.dispose()

    application = FastAPI(
        title=application_settings.app_name,
        version="1.0.0",
        description="Historical BTC/USD and ETH/USD index prices collected from Deribit.",
        lifespan=lifespan,
    )
    application.state.settings = application_settings
    application.state.database = application_database
    application.include_router(health_router)
    application.include_router(prices_router, prefix=application_settings.api_prefix)
    return application


app = create_app()
