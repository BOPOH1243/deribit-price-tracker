from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.db.models import Price
from app.domain.price import PriceSnapshot
from app.domain.tickers import Ticker
from app.repositories.price import PriceRepository


@pytest.mark.asyncio
async def test_add_many_creates_models_and_commits() -> None:
    session = MagicMock()
    session.commit = AsyncMock()
    repository = PriceRepository(session)
    snapshots = [
        PriceSnapshot(Ticker.BTC_USD, Decimal("90000.123"), 100),
        PriceSnapshot(Ticker.ETH_USD, Decimal("3000.456"), 100),
    ]

    await repository.add_many(snapshots)

    models = session.add_all.call_args.args[0]
    assert len(models) == 2
    assert all(isinstance(model, Price) for model in models)
    assert [(model.ticker, model.price, model.timestamp) for model in models] == [
        ("BTC_USD", Decimal("90000.123"), 100),
        ("ETH_USD", Decimal("3000.456"), 100),
    ]
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_latest_filters_by_ticker_and_returns_scalar() -> None:
    expected = SimpleNamespace(ticker="BTC_USD", timestamp=100)
    session = MagicMock()
    session.scalar = AsyncMock(return_value=expected)
    repository = PriceRepository(session)

    result = await repository.get_latest(Ticker.BTC_USD)

    assert result is expected
    statement = session.scalar.await_args.args[0]
    compiled = str(statement.compile(compile_kwargs={"literal_binds": True}))
    assert "prices.ticker = 'BTC_USD'" in compiled
    assert "LIMIT 1" in compiled


@pytest.mark.asyncio
async def test_get_history_applies_date_bounds_and_pagination() -> None:
    session = MagicMock()
    scalar_result = MagicMock()
    scalar_result.all.return_value = []
    session.scalars = AsyncMock(return_value=scalar_result)
    repository = PriceRepository(session)

    result = await repository.get_history(
        ticker=Ticker.ETH_USD,
        date_from=100,
        date_to=200,
        limit=25,
        offset=50,
    )

    assert result == []
    statement = session.scalars.await_args.args[0]
    compiled = str(statement.compile(compile_kwargs={"literal_binds": True}))
    assert "prices.ticker = 'ETH_USD'" in compiled
    assert "prices.timestamp >= 100" in compiled
    assert "prices.timestamp <= 200" in compiled
    assert "LIMIT 25 OFFSET 50" in compiled


@pytest.mark.asyncio
async def test_get_all_filters_orders_and_limits() -> None:
    session = MagicMock()
    scalar_result = MagicMock()
    scalar_result.all.return_value = []
    session.scalars = AsyncMock(return_value=scalar_result)
    repository = PriceRepository(session)

    result = await repository.get_all(Ticker.BTC_USD, limit=10, offset=20)

    assert result == []
    statement = session.scalars.await_args.args[0]
    compiled = str(statement.compile(compile_kwargs={"literal_binds": True}))
    assert "prices.ticker = 'BTC_USD'" in compiled
    assert "ORDER BY prices.timestamp DESC, prices.id DESC" in compiled
    assert "LIMIT 10 OFFSET 20" in compiled
