import json
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Tuple
from sqlalchemy import select, delete, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payment import Payment
from app.models.websocket import WSSubscription, WSSubscriptionRow
from app.schemas.websocket import SubscriptionParams
from app.websocket.filters import payment_matches_filters
from app.websocket.utils import serialize_payment


class SubscriptionManager:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_subscription(
        self, username: str, topic: str, params: SubscriptionParams
    ) -> WSSubscription:
        subscription_id = str(uuid.uuid4())

        subscription = WSSubscription(
            subscription_id=subscription_id,
            username=username,
            topic=topic,
            filters=json.dumps(params.filters or {}),
            sort_by=params.sort_by or "date",
            sort_order=params.sort_order or "desc",
            viewport_offset=params.viewport_offset,
            viewport_limit=params.viewport_limit,
        )

        self.db.add(subscription)
        await self.db.commit()
        await self.db.refresh(subscription)

        return subscription

    async def get_subscription(self, subscription_id: str) -> Optional[WSSubscription]:
        result = await self.db.execute(
            select(WSSubscription).where(
                WSSubscription.subscription_id == subscription_id
            )
        )
        return result.scalar_one_or_none()

    async def get_user_subscriptions(self, username: str) -> List[WSSubscription]:
        result = await self.db.execute(
            select(WSSubscription).where(WSSubscription.username == username)
        )
        return list(result.scalars().all())

    async def get_subscription_by_topic_and_user(
        self, username: str, topic: str
    ) -> List[WSSubscription]:
        result = await self.db.execute(
            select(WSSubscription).where(
                and_(WSSubscription.username == username, WSSubscription.topic == topic)
            )
        )
        return list(result.scalars().all())

    async def update_subscription(
        self, subscription_id: str, **kwargs
    ) -> Optional[WSSubscription]:
        subscription = await self.get_subscription(subscription_id)
        if not subscription:
            return None

        for key, value in kwargs.items():
            setattr(subscription, key, value)

        subscription.updated_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(subscription)

        return subscription

    async def delete_subscription(self, subscription_id: str) -> bool:
        await self.db.execute(
            delete(WSSubscriptionRow).where(
                WSSubscriptionRow.subscription_id == subscription_id
            )
        )
        result = await self.db.execute(
            delete(WSSubscription).where(
                WSSubscription.subscription_id == subscription_id
            )
        )
        await self.db.commit()
        return result.rowcount > 0

    async def cleanup_expired_subscriptions(self, older_than: timedelta) -> int:
        cutoff = datetime.now(timezone.utc) - older_than

        await self.db.execute(
            delete(WSSubscriptionRow).where(
                WSSubscriptionRow.subscription_id.in_(
                    select(WSSubscription.subscription_id).where(
                        WSSubscription.updated_at < cutoff
                    )
                )
            )
        )

        result = await self.db.execute(
            delete(WSSubscription).where(WSSubscription.updated_at < cutoff)
        )
        await self.db.commit()
        return result.rowcount

    async def set_subscription_rows(
        self, subscription_id: str, payments: List[Payment]
    ) -> None:
        await self.db.execute(
            delete(WSSubscriptionRow).where(
                WSSubscriptionRow.subscription_id == subscription_id
            )
        )

        for index, payment in enumerate(payments):
            row = WSSubscriptionRow(
                subscription_id=subscription_id,
                payment_id=payment.id,
                row_index=index,
                payment_data=json.dumps(serialize_payment(payment)),
            )
            self.db.add(row)

        await self.db.commit()

    async def get_subscription_rows(
        self, subscription_id: str
    ) -> List[WSSubscriptionRow]:
        result = await self.db.execute(
            select(WSSubscriptionRow)
            .where(WSSubscriptionRow.subscription_id == subscription_id)
            .order_by(WSSubscriptionRow.row_index)
        )
        return list(result.scalars().all())

    async def add_row(self, subscription_id: str, payment: Payment, index: int) -> None:
        await self.shift_rows(subscription_id, index, 1)

        row = WSSubscriptionRow(
            subscription_id=subscription_id,
            payment_id=payment.id,
            row_index=index,
            payment_data=json.dumps(serialize_payment(payment)),
        )
        self.db.add(row)
        await self.db.commit()

    async def update_row(
        self, subscription_id: str, payment: Payment, index: int
    ) -> None:
        result = await self.db.execute(
            select(WSSubscriptionRow).where(
                and_(
                    WSSubscriptionRow.subscription_id == subscription_id,
                    WSSubscriptionRow.payment_id == payment.id,
                )
            )
        )
        row = result.scalar_one_or_none()

        if row:
            row.row_index = index
            row.payment_data = json.dumps(serialize_payment(payment))
            await self.db.commit()

    async def remove_row(self, subscription_id: str, payment_id: int) -> Optional[int]:
        result = await self.db.execute(
            select(WSSubscriptionRow).where(
                and_(
                    WSSubscriptionRow.subscription_id == subscription_id,
                    WSSubscriptionRow.payment_id == payment_id,
                )
            )
        )
        row = result.scalar_one_or_none()

        if row:
            index = row.row_index
            await self.db.delete(row)
            await self.shift_rows(subscription_id, index + 1, -1)
            await self.db.commit()
            return index

        return None

    async def shift_rows(
        self, subscription_id: str, from_index: int, shift: int
    ) -> None:
        result = await self.db.execute(
            select(WSSubscriptionRow).where(
                and_(
                    WSSubscriptionRow.subscription_id == subscription_id,
                    WSSubscriptionRow.row_index >= from_index,
                )
            )
        )
        rows = result.scalars().all()

        for row in rows:
            row.row_index += shift

        await self.db.commit()

    async def find_matching_subscriptions(
        self, topic: str, payment: Payment
    ) -> List[Tuple[WSSubscription, List[WSSubscriptionRow]]]:
        result = await self.db.execute(
            select(WSSubscription).where(WSSubscription.topic == topic)
        )
        subscriptions = result.scalars().all()

        matching = []
        for subscription in subscriptions:
            filters = json.loads(subscription.filters) if subscription.filters else None

            if payment_matches_filters(payment, filters):
                rows = await self.get_subscription_rows(subscription.subscription_id)
                matching.append((subscription, rows))

        return matching
