import pytest
from httpx import AsyncClient

from tests.conftest import FakePriceService


def seed_prices(service: FakePriceService) -> None:
    service.add("BTC_USD", "90000.10", 100)
    service.add("BTC_USD", "90001.20", 200)
    service.add("BTC_USD", "90002.30", 300)
    service.add("ETH_USD", "3000.40", 200)


@pytest.mark.asyncio
async def test_get_all_prices_filters_by_ticker_and_supports_pagination(
    api_client: tuple[AsyncClient, FakePriceService],
) -> None:
    client, service = api_client
    seed_prices(service)

    response = await client.get(
        "/api/v1/prices",
        params={"ticker": "BTC_USD", "limit": 2, "offset": 0},
    )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 2
    assert [item["timestamp"] for item in payload] == [300, 200]
    assert all(item["ticker"] == "BTC_USD" for item in payload)
    assert payload[0]["price"] == pytest.approx(90002.3)


@pytest.mark.asyncio
async def test_get_all_prices_requires_ticker(
    api_client: tuple[AsyncClient, FakePriceService],
) -> None:
    client, _ = api_client

    response = await client.get("/api/v1/prices")

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_get_latest_price_returns_most_recent_record(
    api_client: tuple[AsyncClient, FakePriceService],
) -> None:
    client, service = api_client
    seed_prices(service)

    response = await client.get("/api/v1/prices/latest", params={"ticker": "BTC_USD"})

    assert response.status_code == 200
    assert response.json()["timestamp"] == 300
    assert response.json()["price"] == pytest.approx(90002.3)


@pytest.mark.asyncio
async def test_get_latest_price_returns_404_when_no_data(
    api_client: tuple[AsyncClient, FakePriceService],
) -> None:
    client, _ = api_client

    response = await client.get("/api/v1/prices/latest", params={"ticker": "ETH_USD"})

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_history_filters_inclusive_date_range(
    api_client: tuple[AsyncClient, FakePriceService],
) -> None:
    client, service = api_client
    seed_prices(service)

    response = await client.get(
        "/api/v1/prices/history",
        params={"ticker": "BTC_USD", "date_from": 200, "date_to": 300},
    )

    assert response.status_code == 200
    assert [item["timestamp"] for item in response.json()] == [300, 200]


@pytest.mark.asyncio
async def test_history_allows_one_sided_date_filter(
    api_client: tuple[AsyncClient, FakePriceService],
) -> None:
    client, service = api_client
    seed_prices(service)

    response = await client.get(
        "/api/v1/prices/history",
        params={"ticker": "BTC_USD", "date_from": 200},
    )

    assert response.status_code == 200
    assert [item["timestamp"] for item in response.json()] == [300, 200]


@pytest.mark.asyncio
async def test_history_requires_at_least_one_date_filter(
    api_client: tuple[AsyncClient, FakePriceService],
) -> None:
    client, _ = api_client

    response = await client.get(
        "/api/v1/prices/history",
        params={"ticker": "BTC_USD"},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_history_rejects_reversed_date_range(
    api_client: tuple[AsyncClient, FakePriceService],
) -> None:
    client, _ = api_client

    response = await client.get(
        "/api/v1/prices/history",
        params={"ticker": "BTC_USD", "date_from": 300, "date_to": 200},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_api_rejects_unsupported_ticker(
    api_client: tuple[AsyncClient, FakePriceService],
) -> None:
    client, _ = api_client

    response = await client.get("/api/v1/prices", params={"ticker": "DOGE_USD"})

    assert response.status_code == 422
