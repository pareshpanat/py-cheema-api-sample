from __future__ import annotations

from datetime import datetime
from typing import Literal

from cheema import Model, field


class OrderCreate(Model):
    customer: str = field(min_len=1, max_len=80)
    item_name: str = field(min_len=1, max_len=100)
    quantity: int = field(ge=1, le=1000)
    unit_price: float = field(ge=0)
    shipping: Literal["standard", "express"] = "standard"


class Order(Model):
    id: int
    customer: str
    item_name: str
    quantity: int
    unit_price: float
    total: float
    shipping: str
    status: str
    # Translated for the caller's language: ?lang=fr, a `lang` cookie or Accept-Language.
    status_text: str
    created_at: datetime
    updated_at: datetime


class OrderSummary(Model):
    orders: int
    placed: int
    cancelled: int
    revenue: float


class ShippingQuote(Model):
    order_id: int
    carrier: str
    shipping: str
    price: float
    days: int


class Receipt(Model):
    order_id: int
    customer: str
    total: float
    # How many tries the send_receipt job needed (1 when it worked first time).
    attempts: int
    sent_at: datetime


class DailyTotal(Model):
    day: str
    orders: int
    revenue: float


class SalesReport(Model):
    days: int
    totals: list[DailyTotal]
