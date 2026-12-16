"""Domain models for PulsePrice."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional


class EvaluationDecision(str, Enum):
    """Possible outcomes when evaluating a PriceQuote against a PriceWatch."""

    TRIGGER = "TRIGGER"
    SKIP_BELOW_THRESHOLD = "SKIP_BELOW_THRESHOLD"
    SKIP_COOLDOWN = "SKIP_COOLDOWN"
    SKIP_OUT_OF_STOCK = "SKIP_OUT_OF_STOCK"
    QUARANTINE_ANOMALY = "QUARANTINE_ANOMALY"


@dataclass(frozen=True)
class PriceQuote:
    """Normalized price observation for a tracked SKU from a retailer adapter."""

    sku: str
    retailer: str
    price: Decimal
    currency: str
    in_stock: bool
    observed_at: datetime
    product_title: str = ""
    product_url: str = ""


@dataclass
class PriceWatch:
    """User-configured watch rule for a specific SKU."""

    watch_id: str
    user_id: str
    sku: str
    currency: str
    baseline_price: Decimal
    target_price: Optional[Decimal] = None
    min_drop_percent: Optional[Decimal] = None
    cooldown_hours: int = 24
    last_alerted_at: Optional[datetime] = None
    last_alerted_price: Optional[Decimal] = None
    hysteresis_drop_percent: Decimal = Decimal("5.0")
    alert_count: int = 0
    active: bool = True


@dataclass(frozen=True)
class EvaluationResult:
    """Deterministic result of evaluating one PriceQuote against one PriceWatch."""

    decision: EvaluationDecision
    reason: str
    drop_percent: Optional[Decimal] = None


@dataclass(frozen=True)
class AlertEvent:
    """Notification payload emitted when a PriceWatch triggers."""

    alert_id: str
    watch_id: str
    user_id: str
    sku: str
    retailer: str
    product_title: str
    product_url: str
    current_price: Decimal
    baseline_price: Decimal
    currency: str
    drop_percent: Decimal
    observed_at: datetime
    reason: str = field(default="Alert threshold satisfied")
