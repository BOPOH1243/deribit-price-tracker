import asyncio
import json
from decimal import Decimal, InvalidOperation
from typing import Any

import aiohttp


class DeribitClientError(Exception):
    """Base exception for errors returned by or occurring while calling Deribit."""


class DeribitTransportError(DeribitClientError):
    """Network, timeout, or non-successful HTTP response."""


class DeribitAPIError(DeribitClientError):
    """JSON-RPC error returned by Deribit."""


class DeribitResponseError(DeribitClientError):
    """Unexpected or invalid response payload."""


class DeribitClient:
    def __init__(self, base_url: str, timeout_seconds: float = 10.0) -> None:
        self._endpoint = f"{base_url.rstrip('/')}/public/get_index_price"
        self._timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self._session: aiohttp.ClientSession | None = None
        self._request_id = 0

    async def __aenter__(self) -> "DeribitClient":
        self._session = aiohttp.ClientSession(timeout=self._timeout)
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    async def get_index_price(self, index_name: str) -> Decimal:
        if self._session is None or self._session.closed:
            raise RuntimeError("DeribitClient must be used as an async context manager")

        self._request_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": "public/get_index_price",
            "params": {"index_name": index_name},
        }

        try:
            async with self._session.post(self._endpoint, json=payload) as response:
                response.raise_for_status()
                data = await response.json(
                    loads=lambda value: json.loads(value, parse_float=Decimal)
                )
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            raise DeribitTransportError(
                f"Failed to request Deribit index {index_name}: {error}"
            ) from error
        except (ValueError, TypeError) as error:
            raise DeribitResponseError(
                f"Deribit returned invalid JSON for index {index_name}"
            ) from error

        if not isinstance(data, dict):
            raise DeribitResponseError("Deribit response must be a JSON object")
        if "error" in data:
            raise DeribitAPIError(
                f"Deribit JSON-RPC error for {index_name}: {data['error']}"
            )

        result = data.get("result")
        if not isinstance(result, dict) or "index_price" not in result:
            raise DeribitResponseError(
                f"Deribit response does not contain result.index_price for {index_name}"
            )

        try:
            price = Decimal(str(result["index_price"]))
        except (InvalidOperation, ValueError, TypeError) as error:
            raise DeribitResponseError(
                f"Deribit returned a non-numeric index price for {index_name}"
            ) from error

        if not price.is_finite() or price <= 0:
            raise DeribitResponseError(
                f"Deribit returned an invalid index price for {index_name}: {price}"
            )

        return price
