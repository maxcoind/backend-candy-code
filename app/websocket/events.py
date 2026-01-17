from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payment import Payment
from app.websocket.manager import ConnectionManager
from app.websocket.subscription import SubscriptionManager
from app.websocket.filters import (
    payment_matches_filters,
    payment_belongs_in_viewport,
    get_next_payment_in_sorted_order,
)
from app.websocket.utils import serialize_payment


class EventProcessor:
    def __init__(self, db: AsyncSession, connection_manager: ConnectionManager):
        self.db = db
        self.connection_manager = connection_manager

    async def handle_payment_created(self, payment: Payment) -> None:
        topic = "payment.updates"
        sub_manager = SubscriptionManager(self.db)

        matching_subscriptions = await sub_manager.find_matching_subscriptions(
            topic, payment
        )

        for subscription, rows in matching_subscriptions:
            belongs_in_viewport, index = await payment_belongs_in_viewport(
                subscription, rows, payment, self.db
            )

            if belongs_in_viewport and index is not None:
                await sub_manager.add_row(subscription.subscription_id, payment, index)

                await sub_manager.update_subscription(
                    subscription.subscription_id, updated_at=datetime.now(timezone.utc)
                )

                message = {
                    "type": "row_added",
                    "subscription_id": subscription.subscription_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "data": {
                        "payment": serialize_payment(payment),
                        "index": index,
                    },
                }

                await self.connection_manager.broadcast_to_subscription(
                    subscription.username, subscription.subscription_id, message
                )

    async def handle_payment_updated(self, payment: Payment) -> None:
        topic = "payment.updates"
        sub_manager = SubscriptionManager(self.db)

        matching_subscriptions = await sub_manager.find_matching_subscriptions(
            topic, payment
        )

        for subscription, rows in matching_subscriptions:
            existing_row = next(
                (row for row in rows if row.payment_id == payment.id), None
            )

            if existing_row:
                filters = subscription.filters
                if isinstance(filters, str):
                    import json

                    filters = json.loads(filters)

                if payment_matches_filters(payment, filters):
                    await sub_manager.update_row(
                        subscription.subscription_id, payment, existing_row.row_index
                    )

                    await sub_manager.update_subscription(
                        subscription.subscription_id,
                        updated_at=datetime.now(timezone.utc),
                    )

                    message = {
                        "type": "row_updated",
                        "subscription_id": subscription.subscription_id,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "data": {
                            "payment": serialize_payment(payment),
                            "index": existing_row.row_index,
                        },
                    }

                    await self.connection_manager.broadcast_to_subscription(
                        subscription.username, subscription.subscription_id, message
                    )
                else:
                    index = await sub_manager.remove_row(
                        subscription.subscription_id, payment.id
                    )

                    if index is not None:
                        replacement = await get_next_payment_in_sorted_order(
                            subscription, [], payment, self.db
                        )

                        if replacement:
                            await sub_manager.add_row(
                                subscription.subscription_id, replacement, index
                            )

                            await sub_manager.update_subscription(
                                subscription.subscription_id,
                                updated_at=datetime.now(timezone.utc),
                            )

                            message = {
                                "type": "row_replaced",
                                "subscription_id": subscription.subscription_id,
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                                "data": {
                                    "removed_payment_id": payment.id,
                                    "added_payment": serialize_payment(replacement),
                                    "index": index,
                                },
                            }

                            await self.connection_manager.broadcast_to_subscription(
                                subscription.username,
                                subscription.subscription_id,
                                message,
                            )
                        else:
                            await sub_manager.update_subscription(
                                subscription.subscription_id,
                                updated_at=datetime.now(timezone.utc),
                            )

                            message = {
                                "type": "row_removed",
                                "subscription_id": subscription.subscription_id,
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                                "data": {"payment_id": payment.id, "index": index},
                            }

                            await self.connection_manager.broadcast_to_subscription(
                                subscription.username,
                                subscription.subscription_id,
                                message,
                            )
            else:
                belongs_in_viewport, index = await payment_belongs_in_viewport(
                    subscription, rows, payment, self.db
                )

                if belongs_in_viewport and index is not None:
                    await sub_manager.add_row(
                        subscription.subscription_id, payment, index
                    )

                    await sub_manager.update_subscription(
                        subscription.subscription_id,
                        updated_at=datetime.now(timezone.utc),
                    )

                    message = {
                        "type": "row_added",
                        "subscription_id": subscription.subscription_id,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "data": {
                            "payment": serialize_payment(payment),
                            "index": index,
                        },
                    }

                    await self.connection_manager.broadcast_to_subscription(
                        subscription.username, subscription.subscription_id, message
                    )

    async def handle_payment_deleted(self, payment: Payment) -> None:
        topic = "payment.updates"
        sub_manager = SubscriptionManager(self.db)

        matching_subscriptions = await sub_manager.find_matching_subscriptions(
            topic, payment
        )

        for subscription, rows in matching_subscriptions:
            index = await sub_manager.remove_row(
                subscription.subscription_id, payment.id
            )

            if index is not None:
                replacement = await get_next_payment_in_sorted_order(
                    subscription, [], payment, self.db
                )

                if replacement:
                    await sub_manager.add_row(
                        subscription.subscription_id, replacement, index
                    )

                    await sub_manager.update_subscription(
                        subscription.subscription_id,
                        updated_at=datetime.now(timezone.utc),
                    )

                    message = {
                        "type": "row_replaced",
                        "subscription_id": subscription.subscription_id,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "data": {
                            "removed_payment_id": payment.id,
                            "added_payment": serialize_payment(replacement),
                            "index": index,
                        },
                    }

                    await self.connection_manager.broadcast_to_subscription(
                        subscription.username, subscription.subscription_id, message
                    )
                else:
                    await sub_manager.update_subscription(
                        subscription.subscription_id,
                        updated_at=datetime.now(timezone.utc),
                    )

                    message = {
                        "type": "row_removed",
                        "subscription_id": subscription.subscription_id,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "data": {"payment_id": payment.id, "index": index},
                    }

                    await self.connection_manager.broadcast_to_subscription(
                        subscription.username, subscription.subscription_id, message
                    )
