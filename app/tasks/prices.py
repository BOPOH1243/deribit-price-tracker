import asyncio
from datetime import datetime, timezone

from sqlalchemy.exc import SQLAlchemyError

from app.celery_app import celery_app
from app.clients.deribit import DeribitClient, DeribitClientError
from app.core.config import Settings
from app.db.database import Database
from app.repositories.price import PriceRepository
from app.services.collector import PriceCollectionError, PriceCollector


async def _collect_prices() -> dict[str, object]:
    settings = Settings()
    database = Database(settings.database_url)
    try:
        async with database.session_factory() as session:
            collector = PriceCollector(
                client_factory=lambda: DeribitClient(
                    base_url=settings.deribit_api_url,
                    timeout_seconds=settings.deribit_timeout_seconds,
                ),
                repository=PriceRepository(session),
                clock=lambda: int(datetime.now(timezone.utc).timestamp()),
            )
            result = await collector.collect()
            return {
                "saved_count": result.saved_count,
                "failed_tickers": list(result.failed_tickers),
            }
    finally:
        await database.dispose()


@celery_app.task(
    name="app.tasks.prices.collect_prices",
    autoretry_for=(DeribitClientError, PriceCollectionError, SQLAlchemyError, OSError),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={"max_retries": 3},
)
def collect_prices() -> dict[str, object]:
    return asyncio.run(_collect_prices())
