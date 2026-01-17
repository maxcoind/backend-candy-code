from typing import Optional, List, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payment import Payment
from app.models.websocket import WSSubscription, WSSubscriptionRow
from app.websocket.query_builder import (
    parse_payment_filters,
    build_payment_query,
    build_paginated_payment_query,
    get_sort_field,
    get_sort_order,
    get_filtered_payments_count,
)


def payment_matches_filters(payment: Payment, filters: Optional[dict]) -> bool:
    if not filters:
        return True

    filter_params = parse_payment_filters(filters)

    if filter_params.customer_id is not None:
        if payment.customer_id != filter_params.customer_id:
            return False

    if filter_params.amount_min is not None:
        if payment.amount < filter_params.amount_min:
            return False

    if filter_params.amount_max is not None:
        if payment.amount > filter_params.amount_max:
            return False

    if filter_params.date_from is not None:
        if payment.date < filter_params.date_from:
            return False

    if filter_params.date_to is not None:
        if payment.date > filter_params.date_to:
            return False

    return True


def get_payment_position_in_viewport(
    payments: List[Payment], payment: Payment, sort_by: str, sort_order: str
) -> Optional[int]:
    sort_field = get_sort_field(sort_by)
    sort_direction = get_sort_order(sort_order)

    payment_value = getattr(payment, sort_field)

    for i, p in enumerate(payments):
        if p.id == payment.id:
            return i

    if sort_direction.__name__ == "desc":
        for i, p in enumerate(payments):
            if payment_value > getattr(p, sort_field):
                return i
        return len(payments)
    else:
        for i, p in enumerate(payments):
            if payment_value < getattr(p, sort_field):
                return i
        return len(payments)


async def payment_belongs_in_viewport(
    subscription: WSSubscription,
    current_rows: List[WSSubscriptionRow],
    payment: Payment,
    db: AsyncSession,
) -> Tuple[bool, Optional[int]]:
    import json

    filters = parse_payment_filters(
        json.loads(subscription.filters) if subscription.filters else None
    )

    if not payment_matches_filters(
        payment, filters.model_dump() if filters.model_dump(exclude_none=True) else None
    ):
        return False, None

    offset = subscription.viewport_offset
    limit = subscription.viewport_limit

    query = build_paginated_payment_query(
        filters=filters,
        sort_by=subscription.sort_by,
        sort_order=subscription.sort_order,
        offset=offset,
        limit=limit + 1,
    )

    result = await db.execute(query)
    viewport_payments = list(result.scalars().all())

    for i, p in enumerate(viewport_payments):
        if p.id == payment.id:
            if i < limit:
                return True, i
            else:
                return False, None

    return False, None


async def get_next_payment_in_sorted_order(
    subscription: WSSubscription,
    current_rows: List[Payment],
    removed_payment: Payment,
    db: AsyncSession,
) -> Optional[Payment]:
    import json

    filters = parse_payment_filters(
        json.loads(subscription.filters) if subscription.filters else None
    )

    offset = subscription.viewport_offset
    limit = subscription.viewport_limit

    query = build_payment_query(
        filters=filters,
        sort_by=subscription.sort_by,
        sort_order=subscription.sort_order,
    )

    excluded_ids = [p.id for p in current_rows] + [removed_payment.id]
    if excluded_ids:
        query = query.where(Payment.id.not_in(excluded_ids))

    query = query.offset(offset + len(current_rows)).limit(1)

    result = await db.execute(query)
    return result.scalar_one_or_none()
