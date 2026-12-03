from dataclasses import dataclass
from decimal import Decimal

from app.domain.tickers import Ticker


@dataclass(frozen=True, slots=True)
class PriceSnapshot:
    ticker: Ticker
    price: Decimal
    timestamp: int
