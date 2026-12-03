from decimal import Decimal
from typing import Any

import aiohttp
import pytest

from app.clients.deribit import (
    DeribitAPIError,
    DeribitClient,
    DeribitResponseError,
    DeribitTransportError,
)


class FakeResponse:
    def __init__(self, payload: Any, error: Exception | None = None) -> None:
        self.payload = payload
        self.error = error

    async def __aenter__(self) -> "FakeResponse":
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        return None

    def raise_for_status(self) -> None:
        if self.error is not None:
            raise self.error

    async def json(self, **kwargs: Any) -> Any:
        return self.payload


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.closed = False
        self.request: tuple[str, dict[str, Any]] | None = None

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self.request = (url, kwargs)
        return self.response

    async def close(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_get_index_price_sends_json_rpc_request_and_returns_decimal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = FakeSession(
        FakeResponse(
            {
                "jsonrpc": "2.0",
                "result": {
                    "index_price": 91234.12345678,
                    "estimated_delivery_price": 91234.12,
                },
                "id": 1,
            }
        )
    )
    monkeypatch.setattr(
        "app.clients.deribit.aiohttp.ClientSession",
        lambda timeout: session,
    )
    client = DeribitClient("https://www.deribit.com/api/v2")

    async with client:
        price = await client.get_index_price("btc_usd")

    assert price == Decimal("91234.12345678")
    assert session.closed is True
    assert session.request is not None
    url, options = session.request
    assert url == "https://www.deribit.com/api/v2/public/get_index_price"
    assert options["json"] == {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "public/get_index_price",
        "params": {"index_name": "btc_usd"},
    }


@pytest.mark.asyncio
async def test_get_index_price_raises_for_json_rpc_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = FakeSession(
        FakeResponse({"jsonrpc": "2.0", "error": {"code": 10009, "message": "bad index"}})
    )
    monkeypatch.setattr(
        "app.clients.deribit.aiohttp.ClientSession",
        lambda timeout: session,
    )

    async with DeribitClient("https://www.deribit.com/api/v2") as client:
        with pytest.raises(DeribitAPIError, match="bad index"):
            await client.get_index_price("unknown_index")


@pytest.mark.asyncio
async def test_get_index_price_rejects_missing_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = FakeSession(FakeResponse({"jsonrpc": "2.0", "result": {}}))
    monkeypatch.setattr(
        "app.clients.deribit.aiohttp.ClientSession",
        lambda timeout: session,
    )

    async with DeribitClient("https://www.deribit.com/api/v2") as client:
        with pytest.raises(DeribitResponseError, match="result.index_price"):
            await client.get_index_price("btc_usd")


@pytest.mark.asyncio
async def test_get_index_price_rejects_non_positive_price(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = FakeSession(FakeResponse({"result": {"index_price": 0}}))
    monkeypatch.setattr(
        "app.clients.deribit.aiohttp.ClientSession",
        lambda timeout: session,
    )

    async with DeribitClient("https://www.deribit.com/api/v2") as client:
        with pytest.raises(DeribitResponseError, match="invalid index price"):
            await client.get_index_price("btc_usd")


@pytest.mark.asyncio
async def test_get_index_price_wraps_transport_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = FakeSession(FakeResponse({}, error=aiohttp.ClientError("connection lost")))
    monkeypatch.setattr(
        "app.clients.deribit.aiohttp.ClientSession",
        lambda timeout: session,
    )

    async with DeribitClient("https://www.deribit.com/api/v2") as client:
        with pytest.raises(DeribitTransportError, match="connection lost"):
            await client.get_index_price("btc_usd")
