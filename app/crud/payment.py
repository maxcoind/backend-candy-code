from typing import List, Optional

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.payment import Payment
from app.schemas.payment import PaymentCreate, PaymentUpdate


async def create(*, session: AsyncSession, payment_create: PaymentCreate) -> Payment:
    db_obj = Payment.model_validate(payment_create)
    session.add(db_obj)
    await session.commit()
    await session.refresh(db_obj)
    return db_obj


async def get(*, session: AsyncSession, payment_id: int) -> Optional[Payment]:
    return await session.get(Payment, payment_id)


async def get_multi(
    *, session: AsyncSession, skip: int = 0, limit: int = 100
) -> List[Payment]:
    statement = select(Payment).offset(skip).limit(limit)
    result = await session.exec(statement)
    return list(result.all())


async def update(
    *, session: AsyncSession, db_obj: Payment, obj_in: PaymentUpdate
) -> Payment:
    obj_data = obj_in.model_dump(exclude_unset=True)
    for field, value in obj_data.items():
        setattr(db_obj, field, value)
    session.add(db_obj)
    await session.commit()
    await session.refresh(db_obj)
    return db_obj


async def remove(*, session: AsyncSession, payment_id: int) -> Optional[Payment]:
    obj = await session.get(Payment, payment_id)
    if obj:
        await session.delete(obj)
        await session.commit()
    return obj
