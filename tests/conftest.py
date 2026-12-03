from collections.abc import AsyncIterator
from decimal import Decimal
from types import SimpleNamespace

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_price_service
from app.core.config import Settings
from app.db.database import Database
from app.domain.tickers import Ticker
from app.main import create_app


class FakePriceService:
    def __init__(self) -> None:
        self.records: list[SimpleNamespace] = []

    async def get_all(self, ticker: Ticker, limit: int, offset: int):
        records = self._for_ticker(ticker)
        return records[offset : offset + limit]

    async def get_latest(self, ticker: Ticker):
        records = self._for_ticker(ticker)
        return records[0] if records else None

    async def get_history(
        self,
        ticker: Ticker,
        date_from: int | None,
        date_to: int | None,
        limit: int,
        offset: int,
    ):
        records = self._for_ticker(ticker)
        if date_from is not None:
            records = [record for record in records if record.timestamp >= date_from]
        if date_to is not None:
            records = [record for record in records if record.timestamp <= date_to]
        return records[offset : offset + limit]

    def add(
        self,
        ticker: str,
        price: str,
        timestamp: int,
    ) -> None:
        next_id = max((record.id for record in self.records), default=0) + 1
        self.records.append(
            SimpleNamespace(
                id=next_id,
                ticker=ticker,
                price=Decimal(price),
                timestamp=timestamp,
            )
        )

    def _for_ticker(self, ticker: Ticker) -> list[SimpleNamespace]:
        return sorted(
            (record for record in self.records if record.ticker == ticker.value),
            key=lambda record: (record.timestamp, record.id),
            reverse=True,
        )


@pytest_asyncio.fixture
async def api_client() -> AsyncIterator[tuple[AsyncClient, FakePriceService]]:
    database = Database(
        "postgresql+asyncpg://deribit:deribit@localhost:5432/deribit_prices"
    )
    application = create_app(settings=Settings(_env_file=None), database=database)
    service = FakePriceService()
    application.dependency_overrides[get_price_service] = lambda: service

    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        yield client, service

    application.dependency_overrides.clear()
    await database.dispose()
