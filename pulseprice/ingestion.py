"""Retailer ingestion helpers and COE-inspired per-adapter circuit breaker."""

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
import re
from typing import Optional

from pulseprice.models import PriceQuote

_INSTALLMENT_PATTERN = re.compile(r"(/mo\b|per\s+month|monthly|financing)", re.IGNORECASE)
_PRICE_PATTERN = re.compile(r"([A-Z]{3})?\s*\$?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)")


def parse_retailer_price(
    raw_text: str,
    default_currency: str = "USD",
) -> Optional[tuple[Decimal, str]]:
    """Parse a price string, rejecting installment/financing strings (COE AI-3)."""
    if not raw_text or _INSTALLMENT_PATTERN.search(raw_text):
        return None
    match = _PRICE_PATTERN.search(raw_text.strip())
    if not match:
        return None
    currency = match.group(1) or default_currency
    amount = Decimal(match.group(2).replace(",", ""))
    return amount, currency


@dataclass(frozen=True)
class _OutcomeSample:
    observed_at: datetime
    is_anomaly: bool


class AdapterCircuitBreaker:
    """Trips when a retailer adapter's anomaly rate exceeds a threshold in a sliding window (COE AI-2)."""

    def __init__(
        self,
        window_minutes: int = 5,
        max_anomaly_rate: float = 0.05,
        min_samples: int = 5,
    ) -> None:
        self._window = timedelta(minutes=window_minutes)
        self._max_anomaly_rate = max_anomaly_rate
        self._min_samples = min_samples
        self._samples_by_retailer: dict[str, deque[_OutcomeSample]] = {}
        self._tripped_retailers: set[str] = set()

    def _prune(self, retailer: str, now: datetime) -> deque[_OutcomeSample]:
        samples = self._samples_by_retailer.setdefault(retailer, deque())
        cutoff = now - self._window
        while samples and samples[0].observed_at < cutoff:
            samples.popleft()
        return samples

    def is_open(self, retailer: str) -> bool:
        """Return True if the circuit breaker is open (adapter paused) for this retailer."""
        return retailer in self._tripped_retailers

    def reset(self, retailer: str) -> None:
        """Manually reset a tripped circuit breaker after operator remediation."""
        self._tripped_retailers.discard(retailer)
        self._samples_by_retailer.pop(retailer, None)

    def record_outcome(self, retailer: str, observed_at: datetime, is_anomaly: bool) -> bool:
        """Record an evaluation outcome; returns True if this call trips the breaker."""
        samples = self._prune(retailer, observed_at)
        samples.append(_OutcomeSample(observed_at=observed_at, is_anomaly=is_anomaly))

        if len(samples) < self._min_samples:
            return False

        anomalies = sum(1 for s in samples if s.is_anomaly)
        anomaly_rate = anomalies / len(samples)
        if anomaly_rate > self._max_anomaly_rate:
            self._tripped_retailers.add(retailer)
            return True
        return False


def build_quote(
    sku: str,
    retailer: str,
    raw_price: str,
    observed_at: datetime,
    in_stock: bool = True,
    product_title: str = "",
    product_url: str = "",
) -> Optional[PriceQuote]:
    """Normalize raw retailer text into a PriceQuote, or return None if rejected by parser guard."""
    parsed = parse_retailer_price(raw_price)
    if parsed is None:
        return None
    price, currency = parsed
    return PriceQuote(
        sku=sku,
        retailer=retailer,
        price=price,
        currency=currency,
        in_stock=in_stock,
        observed_at=observed_at,
        product_title=product_title,
        product_url=product_url,
    )
