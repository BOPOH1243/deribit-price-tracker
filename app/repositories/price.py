from collections.abc import Sequence

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Price
from app.domain.price import PriceSnapshot
from app.domain.tickers import Ticker


class PriceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_many(self, snapshots: Sequence[PriceSnapshot]) -> None:
        if not snapshots:
            return

        self._session.add_all(
            [
                Price(
                    ticker=snapshot.ticker.value,
                    price=snapshot.price,
                    timestamp=snapshot.timestamp,
                )
                for snapshot in snapshots
            ]
        )
        await self._session.commit()

    async def get_all(
        self,
        ticker: Ticker,
        limit: int,
        offset: int,
    ) -> list[Price]:
        statement = (
            select(Price)
            .where(Price.ticker == ticker.value)
            .order_by(Price.timestamp.desc(), Price.id.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.scalars(statement)
        return list(result.all())

    async def get_latest(self, ticker: Ticker) -> Price | None:
        statement = (
            select(Price)
            .where(Price.ticker == ticker.value)
            .order_by(Price.timestamp.desc(), Price.id.desc())
            .limit(1)
        )
        return await self._session.scalar(statement)

    async def get_history(
        self,
        ticker: Ticker,
        date_from: int | None,
        date_to: int | None,
        limit: int,
        offset: int,
    ) -> list[Price]:
        statement: Select[tuple[Price]] = select(Price).where(
            Price.ticker == ticker.value
        )
        if date_from is not None:
            statement = statement.where(Price.timestamp >= date_from)
        if date_to is not None:
            statement = statement.where(Price.timestamp <= date_to)

        statement = (
            statement.order_by(Price.timestamp.desc(), Price.id.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.scalars(statement)
        return list(result.all())
