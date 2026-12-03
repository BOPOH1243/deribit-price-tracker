from app.db.models import Price
from app.domain.tickers import Ticker
from app.repositories.price import PriceRepository


class PriceService:
    def __init__(self, repository: PriceRepository) -> None:
        self._repository = repository

    async def get_all(
        self,
        ticker: Ticker,
        limit: int,
        offset: int,
    ) -> list[Price]:
        return await self._repository.get_all(ticker, limit, offset)

    async def get_latest(self, ticker: Ticker) -> Price | None:
        return await self._repository.get_latest(ticker)

    async def get_history(
        self,
        ticker: Ticker,
        date_from: int | None,
        date_to: int | None,
        limit: int,
        offset: int,
    ) -> list[Price]:
        return await self._repository.get_history(
            ticker=ticker,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
            offset=offset,
        )
