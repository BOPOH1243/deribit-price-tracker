import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Protocol

from app.domain.price import PriceSnapshot
from app.domain.tickers import Ticker


logger = logging.getLogger(__name__)


class IndexPriceClient(Protocol):
    async def __aenter__(self) -> "IndexPriceClient": ...

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None: ...

    async def get_index_price(self, index_name: str) -> Decimal: ...


class SnapshotRepository(Protocol):
    async def add_many(self, snapshots: list[PriceSnapshot]) -> None: ...


@dataclass(frozen=True, slots=True)
class CollectionResult:
    saved_count: int
    failed_tickers: tuple[str, ...]


class PriceCollectionError(RuntimeError):
    pass


class PriceCollector:
    def __init__(
        self,
        client_factory: Callable[[], IndexPriceClient],
        repository: SnapshotRepository,
        clock: Callable[[], int] | None = None,
    ) -> None:
        self._client_factory = client_factory
        self._repository = repository
        self._clock = clock or self._utc_timestamp

    async def collect(self) -> CollectionResult:
        tickers = (Ticker.BTC_USD, Ticker.ETH_USD)
        async with self._client_factory() as client:
            results = await asyncio.gather(
                *(self._fetch_snapshot(client, ticker) for ticker in tickers),
                return_exceptions=True,
            )

        snapshots: list[PriceSnapshot] = []
        failures: list[str] = []
        for ticker, result in zip(tickers, results, strict=True):
            if isinstance(result, asyncio.CancelledError):
                raise result
            if isinstance(result, BaseException):
                if not isinstance(result, Exception):
                    raise result
                failures.append(ticker.value)
                logger.warning(
                    "Failed to collect %s index price: %s",
                    ticker.value,
                    result,
                )
                continue
            snapshots.append(result)

        if not snapshots:
            raise PriceCollectionError(
                "Deribit did not return a valid index price for any configured ticker"
            )

        await self._repository.add_many(snapshots)
        return CollectionResult(
            saved_count=len(snapshots),
            failed_tickers=tuple(failures),
        )

    async def _fetch_snapshot(
        self,
        client: IndexPriceClient,
        ticker: Ticker,
    ) -> PriceSnapshot:
        price = await client.get_index_price(ticker.deribit_index_name)
        return PriceSnapshot(
            ticker=ticker,
            price=price,
            timestamp=self._clock(),
        )

    @staticmethod
    def _utc_timestamp() -> int:
        return int(datetime.now(timezone.utc).timestamp())
