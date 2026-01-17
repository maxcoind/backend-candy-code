from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from app.auth import verify_token
from app.database import getDbSession
from app.schemas.websocket import SubscribeMessage, UnsubscribeMessage
from app.websocket.manager import ConnectionManager, SubscriptionState
from app.websocket.subscription import SubscriptionManager
from app.websocket.query_builder import (
    parse_payment_filters,
    get_filtered_payments,
    get_filtered_payments_count,
    get_sort_field,
    get_sort_order,
)
from app.websocket.utils import serialize_payments

router = APIRouter()

connection_manager = ConnectionManager()

VALID_TOPICS = ["payment.updates"]

MAX_SUBSCRIPTIONS_PER_USER = 10
MAX_VIEWPORT_LIMIT = 100


def get_connection_manager():
    return connection_manager


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(default=None),
    db: AsyncSession = Depends(getDbSession),
):
    username: Optional[str] = None
    if token:
        try:
            token_data = verify_token(token, "access")
            username = token_data.username
        except Exception:
            await websocket.close(code=1008, reason="Invalid token")
            return

    client_id = connection_manager.generate_client_id()
    await connection_manager.connect(client_id, websocket, username)

    try:
        if username:
            await restore_subscriptions(client_id, username, db)

        while True:
            data = await websocket.receive_text()

            try:
                import json

                message = json.loads(data)

                msg_type = message.get("type")

                if msg_type == "subscribe":
                    client_message = SubscribeMessage(**message)
                    await handle_subscribe(client_id, username, client_message, db)
                elif msg_type == "unsubscribe":
                    client_message = UnsubscribeMessage(**message)
                    await handle_unsubscribe(client_id, client_message, db)
                elif msg_type == "ping":
                    pong_message = {"type": "pong", "timestamp": "2026-01-16T12:00:00Z"}
                    await connection_manager.send_message(client_id, pong_message)
                else:
                    error_message = {
                        "type": "error",
                        "timestamp": "2026-01-16T12:00:00Z",
                        "message": "Invalid message type",
                        "code": "INVALID_TYPE",
                    }
                    await connection_manager.send_message(client_id, error_message)
            except Exception:
                error_message = {
                    "type": "error",
                    "timestamp": "2026-01-16T12:00:00Z",
                    "message": "Invalid message format",
                    "code": "INVALID_FORMAT",
                }
                await connection_manager.send_message(client_id, error_message)

    except WebSocketDisconnect:
        await connection_manager.disconnect(client_id)


async def restore_subscriptions(client_id: str, username: str, db: AsyncSession):
    import json
    from datetime import datetime, timezone

    sub_manager = SubscriptionManager(db)
    subscriptions = await sub_manager.get_user_subscriptions(username)

    for sub in subscriptions:
        params_dict = {
            "filters": json.loads(sub.filters) if sub.filters else None,
            "sort_by": sub.sort_by,
            "sort_order": sub.sort_order,
            "viewport_offset": sub.viewport_offset,
            "viewport_limit": sub.viewport_limit,
        }

        from app.schemas.websocket import SubscriptionParams

        params = SubscriptionParams(**params_dict)

        subscription_state = SubscriptionState(
            subscription_id=sub.subscription_id, topic=sub.topic, params=params
        )

        connection_manager.add_subscription(client_id, subscription_state)

        rows = await sub_manager.get_subscription_rows(sub.subscription_id)
        payments = []
        for row in rows:
            payments.append(json.loads(row.payment_data))

        filters = parse_payment_filters(
            json.loads(sub.filters) if sub.filters else None
        )

        total = await get_filtered_payments_count(db, filters)

        subscribed_message = {
            "type": "subscribed",
            "topic": sub.topic,
            "subscription_id": sub.subscription_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": {"payments": payments, "total": total},
        }

        await connection_manager.send_message(client_id, subscribed_message)


async def handle_subscribe(
    client_id: str, username: Optional[str], message: SubscribeMessage, db: AsyncSession
):
    import json
    from datetime import datetime, timezone

    if message.topic not in VALID_TOPICS:
        error_message = {
            "type": "error",
            "timestamp": "2026-01-16T12:00:00Z",
            "message": f"Invalid topic: {message.topic}",
            "code": "INVALID_TOPIC",
        }
        await connection_manager.send_message(client_id, error_message)
        return

    if not username:
        error_message = {
            "type": "error",
            "timestamp": "2026-01-16T12:00:00Z",
            "message": "Authentication required",
            "code": "AUTH_REQUIRED",
        }
        await connection_manager.send_message(client_id, error_message)
        return

    session = connection_manager.get_client_session(client_id)
    if not session:
        return

    if len(session.subscriptions) >= MAX_SUBSCRIPTIONS_PER_USER:
        error_message = {
            "type": "error",
            "timestamp": "2026-01-16T12:00:00Z",
            "message": f"Maximum {MAX_SUBSCRIPTIONS_PER_USER} subscriptions allowed",
            "code": "MAX_SUBSCRIPTIONS",
        }
        await connection_manager.send_message(client_id, error_message)
        return

    if message.params.viewport_limit > MAX_VIEWPORT_LIMIT:
        error_message = {
            "type": "error",
            "timestamp": "2026-01-16T12:00:00Z",
            "message": f"Maximum viewport limit is {MAX_VIEWPORT_LIMIT}",
            "code": "INVALID_VIEWPORT_LIMIT",
        }
        await connection_manager.send_message(client_id, error_message)
        return

    sub_manager = SubscriptionManager(db)
    subscription = await sub_manager.create_subscription(
        username=username, topic=message.topic, params=message.params
    )

    filters = parse_payment_filters(message.params.filters)

    sort_by = message.params.sort_by or "date"
    sort_order = message.params.sort_order or "desc"

    payments = list(
        await get_filtered_payments(
            db,
            filters=filters,
            sort_by=sort_by,
            sort_order=sort_order,
            offset=message.params.viewport_offset,
            limit=message.params.viewport_limit,
        )
    )

    total = await get_filtered_payments_count(db, filters)

    await sub_manager.set_subscription_rows(subscription.subscription_id, payments)

    subscription_state = SubscriptionState(
        subscription_id=subscription.subscription_id,
        topic=message.topic,
        params=message.params,
    )

    connection_manager.add_subscription(client_id, subscription_state)

    subscribed_message = {
        "type": "subscribed",
        "topic": message.topic,
        "subscription_id": subscription.subscription_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": {"payments": serialize_payments(payments), "total": total},
    }

    await connection_manager.send_message(client_id, subscribed_message)


async def handle_unsubscribe(
    client_id: str, message: UnsubscribeMessage, db: AsyncSession
):
    session = connection_manager.get_client_session(client_id)
    if not session:
        return

    subscription_to_remove = None
    for sub_id, sub_state in session.subscriptions.items():
        if sub_state.topic == message.topic:
            subscription_to_remove = sub_id
            break

    if subscription_to_remove:
        connection_manager.remove_subscription(client_id, subscription_to_remove)

        sub_manager = SubscriptionManager(db)
        await sub_manager.delete_subscription(subscription_to_remove)

        unsubscribed_message = {
            "type": "unsubscribed",
            "topic": message.topic,
            "subscription_id": subscription_to_remove,
            "timestamp": "2026-01-16T12:00:00Z",
        }

        await connection_manager.send_message(client_id, unsubscribed_message)
