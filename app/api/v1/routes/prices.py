from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies import get_price_service
from app.domain.tickers import Ticker
from app.schemas.price import PriceResponse
from app.services.price import PriceService

router = APIRouter(prefix="/prices", tags=["prices"])


@router.get("", response_model=list[PriceResponse])
async def get_prices(
    ticker: Ticker,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    service: PriceService = Depends(get_price_service),
) -> list[PriceResponse]:
    records = await service.get_all(ticker=ticker, limit=limit, offset=offset)
    return [PriceResponse.model_validate(record) for record in records]


@router.get("/latest", response_model=PriceResponse)
async def get_latest_price(
    ticker: Ticker,
    service: PriceService = Depends(get_price_service),
) -> PriceResponse:
    record = await service.get_latest(ticker)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No price data found for ticker {ticker.value}",
        )
    return PriceResponse.model_validate(record)


@router.get("/history", response_model=list[PriceResponse])
async def get_price_history(
    ticker: Ticker,
    date_from: int | None = Query(default=None, ge=0),
    date_to: int | None = Query(default=None, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    service: PriceService = Depends(get_price_service),
) -> list[PriceResponse]:
    if date_from is None and date_to is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="At least one of date_from or date_to must be provided",
        )
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from must be less than or equal to date_to",
        )

    records = await service.get_history(
        ticker=ticker,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [PriceResponse.model_validate(record) for record in records]
