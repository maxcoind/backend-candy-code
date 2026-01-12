from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class PaymentBase(BaseModel):
    amount: Decimal = Field(decimal_places=2, max_digits=10, gt=0)
    date: datetime


class PaymentCreate(PaymentBase):
    pass


class PaymentUpdate(BaseModel):
    amount: Optional[Decimal] = Field(None, decimal_places=2, max_digits=10, gt=0)
    date: Optional[datetime] = None


class PaymentRead(PaymentBase):
    id: int

    model_config = ConfigDict(from_attributes=True)
