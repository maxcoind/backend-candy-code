from decimal import Decimal
from datetime import datetime
from typing import Optional, Tuple, List
from sqlalchemy import select, func, desc, asc
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field, field_validator

from app.models.payment import Payment


class PaymentFilterParams(BaseModel):
    customer_id: Optional[int] = None
    amount_min: Optional[Decimal] = Field(None, gt=0)
    amount_max: Optional[Decimal] = Field(None, gt=0)
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None

    @field_validator("amount_min", "amount_max", mode="before")
    def validate_amount(cls, v):
        if v is not None and not isinstance(v, Decimal):
            return Decimal(str(v))
        return v

    @field_validator("date_from", "date_to", mode="before")
    def validate_date(cls, v):
        if v is not None and isinstance(v, str):
            return datetime.fromisoformat(v.replace("Z", "+00:00"))
        return v


def parse_payment_filters(filters: Optional[dict]) -> PaymentFilterParams:
    if not filters:
        return PaymentFilterParams()

    filter_keys = PaymentFilterParams.model_fields.keys()
    filtered_dict = {k: v for k, v in filters.items() if k in filter_keys}
    return PaymentFilterParams(**filtered_dict)


def build_payment_query(
    filters: Optional[PaymentFilterParams] = None,
    sort_by: str = "date",
    sort_order: str = "desc",
) -> select:
    query = select(Payment)

    if filters:
        if filters.customer_id is not None:
            query = query.where(Payment.customer_id == filters.customer_id)
        if filters.amount_min is not None:
            query = query.where(Payment.amount >= filters.amount_min)
        if filters.amount_max is not None:
            query = query.where(Payment.amount <= filters.amount_max)
        if filters.date_from is not None:
            query = query.where(Payment.date >= filters.date_from)
        if filters.date_to is not None:
            query = query.where(Payment.date <= filters.date_to)

    sort_field = get_sort_field(sort_by)
    sort_direction = get_sort_order(sort_order)
    query = query.order_by(sort_direction(getattr(Payment, sort_field)))

    return query


def build_paginated_payment_query(
    filters: Optional[PaymentFilterParams] = None,
    sort_by: str = "date",
    sort_order: str = "desc",
    offset: int = 0,
    limit: int = 20,
) -> select:
    query = build_payment_query(filters, sort_by, sort_order)
    return query.offset(offset).limit(limit)


async def get_filtered_payments(
    db: AsyncSession,
    filters: Optional[PaymentFilterParams] = None,
    sort_by: str = "date",
    sort_order: str = "desc",
    offset: int = 0,
    limit: int = 20,
) -> List[Payment]:
    query = build_paginated_payment_query(filters, sort_by, sort_order, offset, limit)
    result = await db.execute(query)
    return list(result.scalars().all())


async def get_filtered_payments_count(
    db: AsyncSession,
    filters: Optional[PaymentFilterParams] = None,
) -> int:
    query = build_payment_query(filters)
    count_result = await db.execute(select(func.count()).select_from(query.subquery()))
    return count_result.scalar()


def get_sort_field(sort_by: str) -> str:
    sort_fields = {
        "customer_id": "customer_id",
        "amount": "amount",
        "date": "date",
    }
    return sort_fields.get(sort_by, "date")


def get_sort_order(sort_order: str):
    return desc if sort_order == "desc" else asc
