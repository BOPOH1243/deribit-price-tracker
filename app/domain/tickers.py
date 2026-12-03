from enum import Enum


class Ticker(str, Enum):
    BTC_USD = "BTC_USD"
    ETH_USD = "ETH_USD"

    @property
    def deribit_index_name(self) -> str:
        return self.value.lower()
