from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Mapped
from sqlmodel import Field, SQLModel


class TelegramUser(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    telegram_id: Mapped[int] = Field(unique=True, index=True)
    username: Mapped[Optional[str]] = Field(default=None, max_length=32, index=True)
    first_name: str = Field(max_length=64)
    last_name: Optional[str] = Field(default=None, max_length=64)
    language_code: Optional[str] = Field(default=None, max_length=10)
    is_active: Mapped[bool] = Field(default=True, index=True)
    is_bot: Mapped[bool] = Field(default=False)
    created_at: Mapped[datetime] = Field(
        default_factory=lambda: datetime.now(timezone.utc), index=True
    )
    updated_at: Mapped[datetime] = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    last_interaction_at: Optional[datetime] = Field(default=None, index=True)
