from decimal import Decimal
from typing import Any

import pytest

from app.domain.price import PriceSnapshot
from app.services.collector import PriceCollectionError, PriceCollector


class FakeClient:
    def __init__(self, prices: dict[str, Decimal | Exception]) -> None:
        self.prices = prices
        self.requested: list[str] = []

    async def __aenter__(self) -> "FakeClient":
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        return None

    async def get_index_price(self, index_name: str) -> Decimal:
        self.requested.append(index_name)
        result = self.prices[index_name]
        if isinstance(result, Exception):
            raise result
        return result


class FakeRepository:
    def __init__(self) -> None:
        self.saved: list[PriceSnapshot] = []

    async def add_many(self, snapshots: list[PriceSnapshot]) -> None:
        self.saved.extend(snapshots)


@pytest.mark.asyncio
async def test_collector_fetches_and_persists_both_indexes() -> None:
    client = FakeClient(
        {
            "btc_usd": Decimal("90000.12"),
            "eth_usd": Decimal("3000.34"),
        }
    )
    repository = FakeRepository()
    collector = PriceCollector(
        client_factory=lambda: client,
        repository=repository,
        clock=lambda: 1_800_000_000,
    )

    result = await collector.collect()

    assert result.saved_count == 2
    assert result.failed_tickers == ()
    assert client.requested == ["btc_usd", "eth_usd"]
    assert [(item.ticker.value, item.price, item.timestamp) for item in repository.saved] == [
        ("BTC_USD", Decimal("90000.12"), 1_800_000_000),
        ("ETH_USD", Decimal("3000.34"), 1_800_000_000),
    ]


@pytest.mark.asyncio
async def test_collector_persists_success_when_other_ticker_fails() -> None:
    client = FakeClient(
        {
            "btc_usd": Decimal("90000.12"),
            "eth_usd": RuntimeError("temporary failure"),
        }
    )
    repository = FakeRepository()
    collector = PriceCollector(
        client_factory=lambda: client,
        repository=repository,
        clock=lambda: 1_800_000_000,
    )

    result = await collector.collect()

    assert result.saved_count == 1
    assert result.failed_tickers == ("ETH_USD",)
    assert len(repository.saved) == 1
    assert repository.saved[0].ticker.value == "BTC_USD"


@pytest.mark.asyncio
async def test_collector_raises_when_both_tickers_fail() -> None:
    client = FakeClient(
        {
            "btc_usd": RuntimeError("BTC failed"),
            "eth_usd": RuntimeError("ETH failed"),
        }
    )
    repository = FakeRepository()
    collector = PriceCollector(
        client_factory=lambda: client,
        repository=repository,
        clock=lambda: 1_800_000_000,
    )

    with pytest.raises(PriceCollectionError):
        await collector.collect()

    assert repository.saved == []
