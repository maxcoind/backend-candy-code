# WebSocket Topic Subscription Manager - Implementation Specification

## Overview

Create a comprehensive plugin-based topic subscription system for WebSocket connections where:
- Models are registered as plugins via configuration
- WebSocket clients can subscribe to model updates
- All subscriptions are persisted in the database
- Full event bus for inter-service communication
- All subscriptions stored in generic `WSSubscription` table
- Full records sent on model events (created, updated, deleted)
- Model-independent architecture - no concrete model dependencies

---

## Architecture Decisions

**Plugin System:** Models registered as plugins via configuration
**Topic Naming Convention:** `model:singular` (e.g., "payment", "telegram_user")
**Storage Strategy:** Generic `WSSubscription` table for all models
**Event Payload:** Full record sent on model updates
**Event Bus:** Full publish/subscribe system for internal services
**No Filtering:** Filters removed from subscription system - will be implemented per-model separately

---

## Core Concepts

### Abstract Model Protocol

All models must implement the `ModelPlugin` interface to work with the subscription system:

```python
class ModelPlugin(Protocol):
    """Protocol for models that can be subscribed via WebSocket."""

    topic: str  # Unique topic identifier (e.g., "payment", "telegram_user")
    model_class: Type[SQLModel]  # SQLModel class for database operations
    primary_key: str  # Primary key field name (default: "id")

    async def to_dict(self, instance) -> dict:
        """Convert model instance to dictionary for JSON serialization."""
        ...

    async def fetch_initial_data(
        self, session: AsyncSession, params: SubscriptionParams
    ) -> dict:
        """Fetch initial data for subscription. Returns dict with 'items' and 'total'."""
        ...
```

### Model Registry

Central registry for all registered model plugins:

```python
class ModelRegistry:
    """Registry for model plugins."""

    def __init__(self):
        self._plugins: Dict[str, ModelPlugin] = {}

    def register(self, plugin: ModelPlugin) -> None:
        """Register a model plugin."""
        ...

    def get(self, topic: str) -> Optional[ModelPlugin]:
        """Get plugin by topic."""
        ...

    def get_all_topics(self) -> List[str]:
        """Get all registered topics."""
        ...

    def is_valid_topic(self, topic: str) -> bool:
        """Check if topic is registered."""
        ...
```

---

## Phase 1: Database Models

### File: `app/models/websocket.py`

Simplified subscription models without filter fields.

```python
from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class WSSubscription(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    subscription_id: str = Field(unique=True, index=True)
    username: str = Field(index=True)
    topic: str = Field(index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class WSSubscriptionRow(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    subscription_id: str = Field(index=True)
    record_id: int = Field(index=True)  # Generic record_id instead of payment_id
    row_index: int
    record_data: str  # Generic record_data instead of payment_data
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
```

---

## Phase 2: CRUD Layer

### File: `app/crud/websocket.py`

Create CRUD functions for `WSSubscription` and `WSSubscriptionRow` models.

```python
import uuid
from typing import List, Optional
from datetime import datetime, timezone
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.websocket import WSSubscription, WSSubscriptionRow


async def create_subscription(
    *, session: AsyncSession, username: str, topic: str
) -> WSSubscription:
    """Create a new subscription with UUID subscription_id."""
    subscription_id = f"sub_{uuid.uuid4().hex[:12]}"

    db_subscription = WSSubscription(
        subscription_id=subscription_id,
        username=username,
        topic=topic,
    )
    session.add(db_subscription)
    await session.commit()
    await session.refresh(db_subscription)
    return db_subscription


async def get_subscription_by_id(
    *, session: AsyncSession, subscription_id: str
) -> Optional[WSSubscription]:
    """Get subscription by subscription_id."""
    result = await session.execute(
        select(WSSubscription).where(WSSubscription.subscription_id == subscription_id)
    )
    return result.scalar_one_or_none()


async def get_subscriptions_by_topic(
    *, session: AsyncSession, topic: str
) -> List[WSSubscription]:
    """Get all subscriptions for a specific topic."""
    result = await session.execute(
        select(WSSubscription).where(WSSubscription.topic == topic)
    )
    return list(result.scalars().all())


async def get_subscriptions_by_username(
    *, session: AsyncSession, username: str
) -> List[WSSubscription]:
    """Get all subscriptions for a specific user."""
    result = await session.execute(
        select(WSSubscription).where(WSSubscription.username == username)
    )
    return list(result.scalars().all())


async def delete_subscription(
    *, session: AsyncSession, subscription_id: str
) -> Optional[WSSubscription]:
    """Delete subscription by subscription_id."""
    subscription = await get_subscription_by_id(session=session, subscription_id=subscription_id)
    if subscription:
        await session.execute(
            delete(WSSubscription).where(WSSubscription.subscription_id == subscription_id)
        )
        await session.commit()
    return subscription


async def update_subscription(
    *, session: AsyncSession, subscription_id: str
) -> Optional[WSSubscription]:
    """Update subscription timestamp."""
    subscription = await get_subscription_by_id(session=session, subscription_id=subscription_id)
    if subscription:
        subscription.updated_at = datetime.now(timezone.utc)
        session.add(subscription)
        await session.commit()
        await session.refresh(subscription)
    return subscription


async def create_subscription_row(
    *,
    session: AsyncSession,
    subscription_id: str,
    record_id: int,
    row_index: int,
    record_data: dict
) -> WSSubscriptionRow:
    """Create a subscription row entry."""
    import json
    record_data_json = json.dumps(record_data)

    db_row = WSSubscriptionRow(
        subscription_id=subscription_id,
        record_id=record_id,
        row_index=row_index,
        record_data=record_data_json
    )
    session.add(db_row)
    await session.commit()
    await session.refresh(db_row)
    return db_row


async def get_subscription_rows(
    *, session: AsyncSession, subscription_id: str
) -> List[WSSubscriptionRow]:
    """Get all rows for a subscription."""
    result = await session.execute(
        select(WSSubscriptionRow)
        .where(WSSubscriptionRow.subscription_id == subscription_id)
        .order_by(WSSubscriptionRow.row_index)
    )
    return list(result.scalars().all())


async def delete_subscription_rows(
    *, session: AsyncSession, subscription_id: str
) -> int:
    """Delete all rows for a subscription. Returns count of deleted rows."""
    stmt = delete(WSSubscriptionRow).where(WSSubscriptionRow.subscription_id == subscription_id)
    result = await session.execute(stmt)
    await session.commit()
    return result.rowcount


async def get_subscription_row_by_record_id(
    *, session: AsyncSession, subscription_id: str, record_id: int
) -> Optional[WSSubscriptionRow]:
    """Find a row by record_id within a subscription."""
    result = await session.execute(
        select(WSSubscriptionRow).where(
            WSSubscriptionRow.subscription_id == subscription_id,
            WSSubscriptionRow.record_id == record_id
        )
    )
    return result.scalar_one_or_none()


async def delete_subscription_row_by_record_id(
    *, session: AsyncSession, subscription_id: str, record_id: int
) -> bool:
    """Delete a row by record_id within a subscription."""
    row = await get_subscription_row_by_record_id(
        session=session, subscription_id=subscription_id, record_id=record_id
    )
    if row:
        await session.delete(row)
        await session.commit()
        return True
    return False
```

### File: `app/crud/__init__.py`

Update to export new websocket CRUD functions:

```python
from app.crud.payment import create, get, get_multi, remove, update
from app.crud.websocket import (
    create_subscription,
    get_subscription_by_id,
    get_subscriptions_by_topic,
    get_subscriptions_by_username,
    delete_subscription,
    update_subscription,
    create_subscription_row,
    get_subscription_rows,
    delete_subscription_rows,
    get_subscription_row_by_record_id,
    delete_subscription_row_by_record_id,
)

__all__ = [
    "create",
    "get",
    "get_multi",
    "remove",
    "update",
    "create_subscription",
    "get_subscription_by_id",
    "get_subscriptions_by_topic",
    "get_subscriptions_by_username",
    "delete_subscription",
    "update_subscription",
    "create_subscription_row",
    "get_subscription_rows",
    "delete_subscription_rows",
    "get_subscription_row_by_record_id",
    "delete_subscription_row_by_record_id",
]
```

---

## Phase 3: Plugin System

### File: `app/websocket/plugins.py`

Model plugin system and registry.

```python
from typing import Protocol, Type, List, Dict, Optional, runtime_checkable
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession
from app.schemas.websocket import SubscriptionParams


@runtime_checkable
class ModelPlugin(Protocol):
    """Protocol for models that can be subscribed via WebSocket."""

    topic: str
    model_class: Type[SQLModel]
    primary_key: str = "id"

    async def to_dict(self, instance) -> dict:
        """Convert model instance to dictionary for JSON serialization."""
        ...

    async def fetch_initial_data(
        self, session: AsyncSession, params: SubscriptionParams
    ) -> dict:
        """
        Fetch initial data for subscription.
        Returns dict with 'items' (list of records) and 'total' (count).
        """
        ...


class ModelRegistry:
    """Registry for model plugins."""

    def __init__(self):
        self._plugins: Dict[str, ModelPlugin] = {}

    def register(self, plugin: ModelPlugin) -> None:
        """Register a model plugin."""
        if not isinstance(plugin, ModelPlugin):
            raise TypeError(f"Plugin {plugin} does not implement ModelPlugin protocol")

        if plugin.topic in self._plugins:
            raise ValueError(f"Topic '{plugin.topic}' is already registered")

        self._plugins[plugin.topic] = plugin

    def get(self, topic: str) -> Optional[ModelPlugin]:
        """Get plugin by topic."""
        return self._plugins.get(topic)

    def get_all_topics(self) -> List[str]:
        """Get all registered topics."""
        return list(self._plugins.keys())

    def is_valid_topic(self, topic: str) -> bool:
        """Check if topic is registered."""
        return topic in self._plugins

    def get_all_plugins(self) -> Dict[str, ModelPlugin]:
        """Get all registered plugins."""
        return self._plugins.copy()


# Global registry instance
model_registry = ModelRegistry()
```

---

## Phase 4: Subscription Manager

### File: `app/websocket/subscription.py`

Implement SubscriptionManager class that wraps CRUD functions with business logic.

```python
from typing import List, Optional
from sqlmodel.ext.asyncio.session import AsyncSession
from app.models.websocket import WSSubscription, WSSubscriptionRow
from app.crud.websocket import (
    create_subscription as crud_create_subscription,
    get_subscription_by_id,
    get_subscriptions_by_topic,
    get_subscriptions_by_username,
    delete_subscription as crud_delete_subscription,
    update_subscription as crud_update_subscription,
    get_subscription_rows,
    delete_subscription_rows,
    create_subscription_row,
)


class SubscriptionManager:
    """Manager for WebSocket topic subscriptions."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_subscription(
        self, username: str, topic: str
    ) -> WSSubscription:
        """Create a new subscription for a user on a topic."""
        return await crud_create_subscription(
            session=self.db, username=username, topic=topic
        )

    async def delete_subscription(self, subscription_id: str) -> bool:
        """
        Delete a subscription and all its rows.
        Returns True if subscription was deleted, False if not found.
        """
        subscription = await get_subscription_by_id(session=self.db, subscription_id=subscription_id)
        if not subscription:
            return False

        # Delete all associated rows
        await delete_subscription_rows(session=self.db, subscription_id=subscription_id)

        # Delete the subscription
        await crud_delete_subscription(session=self.db, subscription_id=subscription_id)
        return True

    async def get_subscription(self, subscription_id: str) -> Optional[WSSubscription]:
        """Get a subscription by its ID."""
        return await get_subscription_by_id(session=self.db, subscription_id=subscription_id)

    async def get_subscriptions_by_topic(self, topic: str) -> List[WSSubscription]:
        """Get all subscriptions for a specific topic."""
        return await get_subscriptions_by_topic(session=self.db, topic=topic)

    async def get_user_subscriptions(self, username: str) -> List[WSSubscription]:
        """Get all subscriptions for a specific user."""
        return await get_subscriptions_by_username(session=self.db, username=username)

    async def update_subscription_rows(
        self, subscription_id: str, records_data: List[dict]
    ) -> None:
        """
        Replace all rows for a subscription with new record data.
        Used when initial subscription data is loaded.
        """
        # Delete existing rows
        await delete_subscription_rows(session=self.db, subscription_id=subscription_id)

        # Create new rows
        for index, record_data in enumerate(records_data):
            await create_subscription_row(
                session=self.db,
                subscription_id=subscription_id,
                record_id=record_data.get("id"),
                row_index=index,
                record_data=record_data
            )

    async def get_subscription_rows(self, subscription_id: str) -> List[WSSubscriptionRow]:
        """Get all rows for a subscription."""
        return await get_subscription_rows(session=self.db, subscription_id=subscription_id)
```

---

## Phase 5: Event Bus Infrastructure

### File: `app/websocket/events.py`

Implement Event Bus, Event Processor, and Event Model classes.

```python
from typing import Dict, List, Callable, Optional, Literal
from datetime import datetime, timezone
from sqlmodel.ext.asyncio.session import AsyncSession
from app.websocket.manager import ConnectionManager
from app.crud.websocket import get_subscriptions_by_topic
from app.websocket.plugins import model_registry


class ModelEvent:
    """Represents a model event (created, updated, deleted)."""

    def __init__(
        self,
        event_type: Literal["created", "updated", "deleted"],
        topic: str,
        record_id: int,
        record_data: dict,
        metadata: Optional[dict] = None
    ):
        self.event_type = event_type
        self.topic = topic
        self.record_id = record_id
        self.record_data = record_data
        self.metadata = metadata or {}
        self.timestamp = datetime.now(timezone.utc)

    def to_dict(self) -> dict:
        """Convert event to dictionary for JSON serialization."""
        return {
            "event_type": self.event_type,
            "topic": self.topic,
            "record_id": self.record_id,
            "record_data": self.record_data,
            "metadata": self.metadata,
            "timestamp": self.timestamp.isoformat()
        }


class EventBus:
    """Central publish/subscribe system for internal services."""

    def __init__(self):
        self.subscribers: Dict[str, List[Callable]] = {}

    async def publish(self, topic: str, event: ModelEvent) -> None:
        """Publish an event to all subscribers of a topic."""
        handlers = self.subscribers.get(topic, [])
        for handler in handlers:
            try:
                await handler(event)
            except Exception as e:
                print(f"Error in event handler for topic {topic}: {e}")

    async def subscribe(self, topic: str, handler: Callable) -> None:
        """Subscribe a handler to a topic."""
        if topic not in self.subscribers:
            self.subscribers[topic] = []
        self.subscribers[topic].append(handler)

    async def unsubscribe(self, topic: str, handler: Callable) -> None:
        """Unsubscribe a handler from a topic."""
        if topic in self.subscribers:
            self.subscribers[topic] = [h for h in self.subscribers[topic] if h != handler]

    def clear_subscribers(self, topic: Optional[str] = None) -> None:
        """Clear all subscribers or subscribers for a specific topic."""
        if topic:
            self.subscribers.pop(topic, None)
        else:
            self.subscribers.clear()


class EventProcessor:
    """Processes model events and broadcasts to WebSocket subscribers."""

    def __init__(self, db: AsyncSession, connection_manager: ConnectionManager):
        self.db = db
        self.connection_manager = connection_manager

    async def publish_model_event(
        self,
        topic: str,
        event_type: Literal["created", "updated", "deleted"],
        record_id: int,
        record_data: dict
    ) -> None:
        """Publish a model event via the event bus."""
        event = ModelEvent(
            event_type=event_type,
            topic=topic,
            record_id=record_id,
            record_data=record_data
        )
        await self.broadcast_to_subscribers(topic, event)

    async def broadcast_to_subscribers(self, topic: str, event: ModelEvent) -> None:
        """Broadcast an event to all WebSocket subscribers for a topic."""
        subscriptions = await get_subscriptions_by_topic(session=self.db, topic=topic)

        for subscription in subscriptions:
            session = self.connection_manager.get_client_session(subscription.subscription_id)

            if session:
                message = {
                    "type": "event",
                    "topic": topic,
                    "event_type": event.event_type,
                    "subscription_id": subscription.subscription_id,
                    "data": event.record_data,
                    "timestamp": event.timestamp.isoformat()
                }
                await self.connection_manager.send_message(subscription.subscription_id, message)
```

### File: `app/websocket/event_bus.py`

Global event bus singleton for application-wide event handling.

```python
from app.websocket.events import EventBus, EventProcessor

event_bus = EventBus()


async def get_event_processor(db_session, connection_manager):
    """Factory function to create EventProcessor instances."""
    return EventProcessor(db_session, connection_manager)


# Example: Register internal event handlers
# @event_bus.subscribe("payment")
# async def internal_payment_handler(event: ModelEvent):
#     # Handle payment events for internal services
#     pass
```

---

## Phase 6: WebSocket Message Schemas

### File: `app/schemas/websocket.py`

Simplified message schemas without filters.

```python
from datetime import datetime, timezone
from typing import Optional, Literal, Union, List
from pydantic import BaseModel, Field


class SubscriptionParams(BaseModel):
    """Simplified subscription params without filters."""
    event_types: List[Literal["created", "updated", "deleted"]] = Field(
        default_factory=lambda: ["created", "updated", "deleted"]
    )


class SubscribeMessage(BaseModel):
    type: Literal["subscribe"]
    topic: str
    params: SubscriptionParams = Field(default_factory=SubscriptionParams)


class UnsubscribeMessage(BaseModel):
    type: Literal["unsubscribe"]
    topic: str


class PingMessage(BaseModel):
    type: Literal["ping"]


ClientMessage = Union[SubscribeMessage, UnsubscribeMessage, PingMessage]


class ServerMessage(BaseModel):
    type: str
    topic: Optional[str] = None
    subscription_id: Optional[str] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    data: Optional[dict] = None
    message: Optional[str] = None


class SubscribedData(BaseModel):
    """Generic subscribed data response."""
    items: list[dict]
    total: int


class EventData(BaseModel):
    """Event data sent to subscribers."""
    event_type: Literal["created", "updated", "deleted"]
    topic: str
    subscription_id: str
    record_data: dict
    timestamp: datetime
```

---

## Phase 7: WebSocket Routes

### File: `app/websocket/routes.py`

Enhanced WebSocket routes with plugin system integration.

```python
from typing import Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import verify_token
from app.database import getDbSession
from app.schemas.websocket import (
    SubscribeMessage,
    UnsubscribeMessage,
)
from app.websocket.manager import ConnectionManager, SubscriptionState
from app.websocket.subscription import SubscriptionManager
from app.websocket.plugins import model_registry

router = APIRouter()

connection_manager = ConnectionManager()

MAX_SUBSCRIPTIONS_PER_USER = 10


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


async def handle_subscribe(
    client_id: str, username: Optional[str], message: SubscribeMessage, db: AsyncSession
):
    import json
    from datetime import datetime, timezone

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

    # Validate topic
    if not model_registry.is_valid_topic(message.topic):
        valid_topics = model_registry.get_all_topics()
        error_message = {
            "type": "error",
            "timestamp": "2026-01-16T12:00:00Z",
            "message": f"Invalid topic. Valid topics: {', '.join(valid_topics)}",
            "code": "INVALID_TOPIC",
        }
        await connection_manager.send_message(client_id, error_message)
        return

    # Create subscription
    sub_manager = SubscriptionManager(db)
    subscription = await sub_manager.create_subscription(
        username=username, topic=message.topic
    )

    subscription_state = SubscriptionState(
        subscription_id=subscription.subscription_id,
        topic=message.topic,
        params=message.params,
    )

    connection_manager.add_subscription(client_id, subscription_state)

    # Fetch initial data using plugin
    plugin = model_registry.get(message.topic)
    if plugin:
        initial_data = await plugin.fetch_initial_data(db, message.params)

        subscribed_message = {
            "type": "subscribed",
            "topic": message.topic,
            "subscription_id": subscription.subscription_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": initial_data,
        }

        await connection_manager.send_message(client_id, subscribed_message)
    else:
        error_message = {
            "type": "error",
            "timestamp": "2026-01-16T12:00:00Z",
            "message": f"Plugin not found for topic: {message.topic}",
            "code": "PLUGIN_NOT_FOUND",
        }
        await connection_manager.send_message(client_id, error_message)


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
```

---

## Phase 8: Model Plugin Examples

### File: `app/websocket/plugins/payment_plugin.py`

Example Payment model plugin implementation.

```python
from typing import Type
from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession
from app.models.payment import Payment
from app.websocket.plugins import ModelPlugin
from app.schemas.websocket import SubscriptionParams


class PaymentPlugin(ModelPlugin):
    """Plugin for Payment model."""

    topic: str = "payment"
    model_class: Type[SQLModel] = Payment
    primary_key: str = "id"

    async def to_dict(self, instance: Payment) -> dict:
        """Convert payment instance to dictionary."""
        return {
            "id": instance.id,
            "customer_id": instance.customer_id,
            "amount": float(instance.amount),
            "date": instance.date.isoformat() if instance.date else None
        }

    async def fetch_initial_data(
        self, session: AsyncSession, params: SubscriptionParams
    ) -> dict:
        """Fetch initial payments for subscription."""
        # Simple query without filtering
        query = select(Payment).order_by(Payment.date.desc()).limit(100)
        result = await session.execute(query)
        payments = result.scalars().all()

        return {
            "items": [await self.to_dict(p) for p in payments],
            "total": len(payments)
        }
```

### File: `app/websocket/plugins/telegram_user_plugin.py`

Example TelegramUser model plugin implementation.

```python
from typing import Type
from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession
from app.models.telegram_user import TelegramUser
from app.websocket.plugins import ModelPlugin
from app.schemas.websocket import SubscriptionParams


class TelegramUserPlugin(ModelPlugin):
    """Plugin for TelegramUser model."""

    topic: str = "telegram_user"
    model_class: Type[SQLModel] = TelegramUser
    primary_key: str = "id"

    async def to_dict(self, instance: TelegramUser) -> dict:
        """Convert telegram user instance to dictionary."""
        return {
            "id": instance.id,
            "telegram_id": instance.telegram_id,
            "username": instance.username,
            "first_name": instance.first_name,
            "last_name": instance.last_name,
            "language_code": instance.language_code,
            "is_active": instance.is_active,
            "is_bot": instance.is_bot,
            "created_at": instance.created_at.isoformat() if instance.created_at else None,
            "updated_at": instance.updated_at.isoformat() if instance.updated_at else None,
            "last_interaction_at": instance.last_interaction_at.isoformat() if instance.last_interaction_at else None
        }

    async def fetch_initial_data(
        self, session: AsyncSession, params: SubscriptionParams
    ) -> dict:
        """Fetch initial telegram users for subscription."""
        # Simple query without filtering
        query = select(TelegramUser).order_by(TelegramUser.created_at.desc()).limit(100)
        result = await session.execute(query)
        users = result.scalars().all()

        return {
            "items": [await self.to_dict(u) for u in users],
            "total": len(users)
        }
```

---

## Phase 9: Plugin Configuration and Registration

### File: `app/websocket/plugins/__init__.py`

Plugin initialization and registration.

```python
from app.websocket.plugins import ModelRegistry, model_registry, ModelPlugin
from app.websocket.plugins.payment_plugin import PaymentPlugin
from app.websocket.plugins.telegram_user_plugin import TelegramUserPlugin


def register_plugins():
    """Register all model plugins."""
    registry = model_registry

    # Register plugins
    registry.register(PaymentPlugin())
    registry.register(TelegramUserPlugin())


__all__ = [
    "ModelPlugin",
    "ModelRegistry",
    "model_registry",
    "PaymentPlugin",
    "TelegramUserPlugin",
    "register_plugins",
]
```

---

## Phase 10: API Integration Helper

### File: `app/websocket/integration.py`

Helper functions for integrating model events from API endpoints.

```python
from typing import Literal
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession
from app.websocket.events import EventProcessor


class ModelEventHelper:
    """Helper for triggering model events from API endpoints."""

    @staticmethod
    async def trigger_event(
        db: AsyncSession,
        connection_manager,
        topic: str,
        event_type: Literal["created", "updated", "deleted"],
        instance: SQLModel,
        to_dict_func: callable
    ) -> None:
        """
        Trigger a model event.

        Args:
            db: Database session
            connection_manager: WebSocket connection manager
            topic: Model topic
            event_type: Event type (created, updated, deleted)
            instance: Model instance
            to_dict_func: Function to convert instance to dict
        """
        from app.websocket.event_bus import get_event_processor

        record_id = getattr(instance, "id")
        record_data = to_dict_func(instance)

        event_processor = get_event_processor(db, connection_manager)
        await event_processor.publish_model_event(
            topic=topic,
            event_type=event_type,
            record_id=record_id,
            record_data=record_data
        )
```

### File: `app/api/payments.py`

Updated with event triggers using helper.

```python
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks

from app.auth import get_current_user
from app.crud import payment as payment_crud
from app.crud.payment import SortField, SortOrder
from app.database import getDbSession
from app.models.payment import Payment
from app.schemas.payment import PaymentCreate, PaymentRead, PaymentUpdate
from app.websocket.routes import get_connection_manager
from app.websocket.integration import ModelEventHelper
from app.websocket.plugins.payment_plugin import PaymentPlugin

router = APIRouter()


async def trigger_payment_event(payment: Payment, event_type: str, session):
    """Trigger payment event via EventProcessor."""
    connection_manager = get_connection_manager()

    plugin = PaymentPlugin()
    await ModelEventHelper.trigger_event(
        db=session,
        connection_manager=connection_manager,
        topic="payment",
        event_type=event_type,
        instance=payment,
        to_dict_func=plugin.to_dict
    )


@router.post("/", response_model=PaymentRead, status_code=status.HTTP_201_CREATED)
async def create_payment(
    *,
    session=Depends(getDbSession),
    payment_in: PaymentCreate,
    current_user: str = Depends(get_current_user),
    background_tasks: BackgroundTasks,
) -> Payment:
    payment = await payment_crud.create(session=session, payment_create=payment_in)
    background_tasks.add_task(trigger_payment_event, payment, "created", session)
    return payment


@router.get("/{payment_id}", response_model=PaymentRead)
async def read_payment(
    *,
    session=Depends(getDbSession),
    payment_id: int,
    current_user: str = Depends(get_current_user),
) -> Payment:
    payment = await payment_crud.get(session=session, payment_id=payment_id)
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found"
        )
    return payment


@router.get("/", response_model=List[PaymentRead])
async def read_payments(
    *,
    session=Depends(getDbSession),
    skip: int = 0,
    limit: int = 100,
    customer_id: Optional[int] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    sort_by: Optional[SortField] = Query(
        None, description="Field to sort by (customer_id, amount, date)"
    ),
    sort_order: Optional[SortOrder] = Query(
        SortOrder.asc, description="Sort order (asc, desc)"
    ),
    current_user: str = Depends(get_current_user),
) -> List[Payment]:
    payments = await payment_crud.get_multi(
        session=session,
        skip=skip,
        limit=limit,
        customer_id=customer_id,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return payments


@router.put("/{payment_id}", response_model=PaymentRead)
async def update_payment(
    *,
    session=Depends(getDbSession),
    payment_id: int,
    payment_in: PaymentUpdate,
    current_user: str = Depends(get_current_user),
    background_tasks: BackgroundTasks,
) -> Payment:
    db_payment = await payment_crud.get(session=session, payment_id=payment_id)
    if not db_payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found"
        )
    payment = await payment_crud.update(
        session=session, db_obj=db_payment, obj_in=payment_in
    )
    background_tasks.add_task(trigger_payment_event, payment, "updated", session)
    return payment


@router.delete("/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_payment(
    *,
    session=Depends(getDbSession),
    payment_id: int,
    current_user: str = Depends(get_current_user),
    background_tasks: BackgroundTasks,
) -> None:
    payment = await payment_crud.remove(session=session, payment_id=payment_id)
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found"
        )
    background_tasks.add_task(trigger_payment_event, payment, "deleted", session)
```

### File: `app/api/telegram_users.py`

Updated with event triggers using helper.

```python
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks

from app.auth import get_current_user
from app.crud.telegram_user import (
    create_telegram_user,
    get_telegram_user,
    get_telegram_users,
    update_telegram_user,
    soft_delete_telegram_user,
    update_last_interaction,
)
from app.database import getDbSession
from app.models.telegram_user import TelegramUser
from app.schemas.telegram_user import (
    TelegramUserCreate,
    TelegramUserRead,
    TelegramUserUpdate,
)
from app.websocket.routes import get_connection_manager
from app.websocket.integration import ModelEventHelper
from app.websocket.plugins.telegram_user_plugin import TelegramUserPlugin

router = APIRouter()


async def trigger_user_event(user: TelegramUser, event_type: str, session):
    """Trigger telegram user event via EventProcessor."""
    connection_manager = get_connection_manager()

    plugin = TelegramUserPlugin()
    await ModelEventHelper.trigger_event(
        db=session,
        connection_manager=connection_manager,
        topic="telegram_user",
        event_type=event_type,
        instance=user,
        to_dict_func=plugin.to_dict
    )


@router.post("/", response_model=TelegramUserRead, status_code=status.HTTP_201_CREATED)
async def create(
    *,
    session=Depends(getDbSession),
    user_create: TelegramUserCreate,
    current_user: str = Depends(get_current_user),
    background_tasks: BackgroundTasks,
) -> TelegramUser:
    user = await create_telegram_user(session, user_create)
    background_tasks.add_task(trigger_user_event, user, "created", session)
    return user


@router.get("/{telegram_id}", response_model=TelegramUserRead)
async def read(
    *,
    session=Depends(getDbSession),
    telegram_id: int,
    current_user: str = Depends(get_current_user),
) -> TelegramUser:
    user = await get_telegram_user(session, telegram_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Telegram user not found"
        )
    return user


@router.get("/", response_model=List[TelegramUserRead])
async def read_many(
    *,
    session=Depends(getDbSession),
    skip: int = 0,
    limit: int = 100,
    telegram_id: Optional[int] = Query(None),
    username: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    is_bot: Optional[bool] = Query(None),
    created_from: Optional[datetime] = Query(None),
    created_to: Optional[datetime] = Query(None),
    updated_from: Optional[datetime] = Query(None),
    updated_to: Optional[datetime] = Query(None),
    sort_by: Optional[str] = Query(
        None,
        description="Field to sort by (telegram_id, username, created_at, updated_at, last_interaction_at)",
    ),
    sort_order: Optional[str] = Query("desc", description="Sort order (asc, desc)"),
    current_user: str = Depends(get_current_user),
) -> List[TelegramUser]:
    return await get_telegram_users(
        session=session,
        skip=skip,
        limit=limit,
        telegram_id=telegram_id,
        username=username,
        is_active=is_active,
        is_bot=is_bot,
        created_from=created_from,
        created_to=created_to,
        updated_from=updated_from,
        updated_to=updated_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.put("/{telegram_id}", response_model=TelegramUserRead)
async def update(
    *,
    session=Depends(getDbSession),
    telegram_id: int,
    user_update: TelegramUserUpdate,
    current_user: str = Depends(get_current_user),
    background_tasks: BackgroundTasks,
) -> TelegramUser:
    db_user = await get_telegram_user(session, telegram_id)
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Telegram user not found"
        )
    user = await update_telegram_user(session, db_user, user_update)
    background_tasks.add_task(trigger_user_event, user, "updated", session)
    return user


@router.delete("/{telegram_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(
    *,
    session=Depends(getDbSession),
    telegram_id: int,
    current_user: str = Depends(get_current_user),
    background_tasks: BackgroundTasks,
) -> None:
    user = await get_telegram_user(session, telegram_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Telegram user not found"
        )
    await soft_delete_telegram_user(session, telegram_id)
    background_tasks.add_task(trigger_user_event, user, "deleted", session)


@router.patch("/{telegram_id}/last-interaction", response_model=TelegramUserRead)
async def update_interaction(
    *,
    session=Depends(getDbSession),
    telegram_id: int,
    current_user: str = Depends(get_current_user),
    background_tasks: BackgroundTasks,
) -> TelegramUser:
    user = await update_last_interaction(session, telegram_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Telegram user not found"
        )
    background_tasks.add_task(trigger_user_event, user, "updated", session)
    return user
```

---

## Phase 11: Main Application Setup

### File: `app/main.py`

Initialize plugin system on application startup.

```python
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .api import payments_router
from .api.auth import router as auth_router
from .api.telegram_users import router as telegram_users_router
from .websocket.routes import router as ws_router
from .config import settings
from .database import create_db_and_tables, get_engine
from .logger import get_logger, get_logging_config, setup_logging
from .websocket.plugins import register_plugins

setup_logging(settings.LOG_LEVEL, settings.LOG_FORMAT, settings.LOG_FILE)
logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan - startup and shutdown events."""
    logger.info("Initializing database models...")
    await create_db_and_tables(get_engine())
    logger.info("Database models initialized successfully")

    # Initialize model plugins
    logger.info("Registering model plugins...")
    register_plugins()
    logger.info(f"Registered topics: {', '.join(register_plugins.__globals__['model_registry'].get_all_topics())}")

    yield
    logger.info("Shutting down...")
    await get_engine().dispose()
    logger.info("Database engine disposed")


app = FastAPI(lifespan=lifespan)

app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(payments_router, prefix="/api/v1/payments", tags=["payments"])
app.include_router(
    telegram_users_router, prefix="/api/v1/telegram-users", tags=["telegram-users"]
)
app.include_router(ws_router, prefix="/ws", tags=["websocket"])

origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    """Health check endpoint to verify application and database status."""
    try:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return {"status": "error", "database": "disconnected"}


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        log_config=get_logging_config(
            settings.LOG_LEVEL, settings.LOG_FORMAT, settings.LOG_FILE
        ),
    )
```

---

## Phase 12: Updated Exports

### File: `app/websocket/__init__.py`

Update to export all new modules.

```python
from app.websocket.manager import ConnectionManager, SubscriptionState, ClientSession
from app.websocket.subscription import SubscriptionManager
from app.websocket.events import EventProcessor, EventBus, ModelEvent
from app.websocket.event_bus import event_bus, get_event_processor
from app.websocket.plugins import ModelPlugin, ModelRegistry, model_registry, register_plugins
from app.websocket.integration import ModelEventHelper
from app.websocket.routes import router as websocket_router

__all__ = [
    "ConnectionManager",
    "SubscriptionState",
    "ClientSession",
    "SubscriptionManager",
    "EventProcessor",
    "EventBus",
    "ModelEvent",
    "event_bus",
    "get_event_processor",
    "ModelPlugin",
    "ModelRegistry",
    "model_registry",
    "register_plugins",
    "ModelEventHelper",
    "websocket_router",
]
```

---

## Summary of Files

### New Files Created:
1. `app/crud/websocket.py` - CRUD functions for WSSubscription & WSSubscriptionRow
2. `app/websocket/subscription.py` - SubscriptionManager class
3. `app/websocket/events.py` - EventBus, EventProcessor, ModelEvent classes
4. `app/websocket/event_bus.py` - Global event bus singleton
5. `app/websocket/plugins/__init__.py` - Plugin system and registry
6. `app/websocket/plugins/plugins.py` - ModelPlugin protocol and ModelRegistry
7. `app/websocket/plugins/payment_plugin.py` - Payment model plugin example
8. `app/websocket/plugins/telegram_user_plugin.py` - TelegramUser model plugin example
9. `app/websocket/integration.py` - Helper for API event integration
10. `WEBSOCKET_IMPLEMENTATION.md` - This specification document

### Files Modified:
1. `app/models/websocket.py` - Simplified subscription models (removed filters)
2. `app/crud/__init__.py` - Export new websocket CRUD functions
3. `app/schemas/websocket.py` - Simplified subscription params (removed filters)
4. `app/api/telegram_users.py` - Add event triggers using helper
5. `app/api/payments.py` - Update event triggers using helper
6. `app/websocket/routes.py` - Enhanced with plugin system integration
7. `app/main.py` - Initialize plugin system on startup
8. `app/websocket/__init__.py` - Export new modules

---

## Implementation Priority

### High Priority (Required for basic functionality):
- Phase 1: Database Models
- Phase 2: CRUD Layer
- Phase 3: Plugin System
- Phase 4: Subscription Manager

### Medium Priority (Core event system):
- Phase 5: Event Bus Infrastructure
- Phase 6: WebSocket Message Schemas
- Phase 7: WebSocket Routes
- Phase 8: Model Plugin Examples

### Lower Priority (Integration enhancements):
- Phase 9: Plugin Configuration and Registration
- Phase 10: API Integration Helper
- Phase 11: Main Application Setup
- Phase 12: Updated Exports

---

## Adding New Models

To add a new model to the subscription system:

1. **Create a new plugin** in `app/websocket/plugins/your_model_plugin.py`:

```python
from typing import Type
from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession
from app.models.your_model import YourModel
from app.websocket.plugins import ModelPlugin
from app.schemas.websocket import SubscriptionParams


class YourModelPlugin(ModelPlugin):
    topic: str = "your_model"
    model_class: Type[SQLModel] = YourModel
    primary_key: str = "id"

    async def to_dict(self, instance: YourModel) -> dict:
        return {
            "id": instance.id,
            # ... other fields
        }

    async def fetch_initial_data(
        self, session: AsyncSession, params: SubscriptionParams
    ) -> dict:
        query = select(YourModel)
        result = await session.execute(query)
        items = result.scalars().all()

        return {
            "items": [await self.to_dict(i) for i in items],
            "total": len(items)
        }
```

2. **Register the plugin** in `app/websocket/plugins/__init__.py`:

```python
from app.websocket.plugins.your_model_plugin import YourModelPlugin

def register_plugins():
    # ... existing plugins
    model_registry.register(YourModelPlugin())
```

3. **Add event triggers** in your API endpoints using `ModelEventHelper`:

```python
from app.websocket.integration import ModelEventHelper
from app.websocket.plugins.your_model_plugin import YourModelPlugin

async def trigger_your_model_event(instance: YourModel, event_type: str, session):
    connection_manager = get_connection_manager()
    plugin = YourModelPlugin()
    await ModelEventHelper.trigger_event(
        db=session,
        connection_manager=connection_manager,
        topic="your_model",
        event_type=event_type,
        instance=instance,
        to_dict_func=plugin.to_dict
    )
```

---

## Future Enhancements

1. **Configuration-Based Plugin Loading:** Load plugins from config file instead of hardcoding
2. **Dynamic Plugin Registration:** Allow adding/removing plugins at runtime
3. **Plugin Discovery:** Auto-discover plugins from specific directories
4. **Filtering System:** Separate per-model filtering system (decoupled from subscriptions)
5. **Event Replay:** Support for historical event replay
6. **Authentication:** Topic-level access control
7. **Rate Limiting:** Prevent abuse of subscription system
8. **Monitoring:** Metrics for subscriptions, events, and broadcasts
9. **Pagination:** Proper pagination for initial data fetch
10. **Performance Optimization:** Batch event publishing, connection pooling
