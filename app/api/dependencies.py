from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.dependencies import get_session
from app.repositories.price import PriceRepository
from app.services.price import PriceService


def get_price_service(
    session: AsyncSession = Depends(get_session),
) -> PriceService:
    return PriceService(PriceRepository(session))
