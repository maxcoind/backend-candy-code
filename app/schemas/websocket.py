from datetime import datetime, timezone
from typing import Optional, Literal, Union
from pydantic import BaseModel, Field


class SubscriptionParams(BaseModel):
    filters: Optional[dict] = None
    sort_by: Optional[str] = "date"
    sort_order: Optional[Literal["asc", "desc"]] = "desc"
    viewport_offset: int = 0
    viewport_limit: int = 20


class SubscribeMessage(BaseModel):
    type: Literal["subscribe"]
    topic: str
    params: SubscriptionParams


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


class RowAddedData(BaseModel):
    payment: dict
    index: int


class RowUpdatedData(BaseModel):
    payment: dict
    index: int


class RowRemovedData(BaseModel):
    payment_id: int
    index: int


class RowReplacedData(BaseModel):
    removed_payment_id: int
    added_payment: dict
    index: int


class SubscribedData(BaseModel):
    payments: list[dict]
    total: int
