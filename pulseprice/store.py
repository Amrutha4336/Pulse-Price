"""In-memory watch repository and quarantine store with SKU-level deduplication."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pulseprice.models import PriceQuote, PriceWatch


@dataclass(frozen=True)
class QuarantinedQuoteRecord:
    """Audit record for a quote blocked by anomaly guardrails."""

    quote: PriceQuote
    watch_id: str
    reason: str
    recorded_at: datetime


class WatchStore:
    """Stores PriceWatch entities indexed by watch_id and canonical SKU."""

    def __init__(self) -> None:
        self._watches_by_id: dict[str, PriceWatch] = {}
        self._watch_ids_by_sku: dict[str, list[str]] = defaultdict(list)
        self._quarantined: list[QuarantinedQuoteRecord] = []

    def add_watch(self, watch: PriceWatch) -> PriceWatch:
        """Register a watch; raises ValueError if watch_id already exists."""
        if watch.watch_id in self._watches_by_id:
            raise ValueError(f"Watch '{watch.watch_id}' already exists")
        self._watches_by_id[watch.watch_id] = watch
        self._watch_ids_by_sku[watch.sku].append(watch.watch_id)
        return watch

    def get_watch(self, watch_id: str) -> Optional[PriceWatch]:
        """Return a watch by ID, or None if not found."""
        return self._watches_by_id.get(watch_id)

    def get_active_watches_for_sku(self, sku: str) -> list[PriceWatch]:
        """Return all active watches mapped to a canonical SKU (deduplicated polling target)."""
        return [
            self._watches_by_id[wid]
            for wid in self._watch_ids_by_sku.get(sku, [])
            if self._watches_by_id[wid].active
        ]

    def list_tracked_skus(self) -> list[str]:
        """Return unique SKUs that have at least one active watch."""
        return [
            sku
            for sku in self._watch_ids_by_sku
            if self.get_active_watches_for_sku(sku)
        ]

    def record_alert_sent(
        self,
        watch_id: str,
        alerted_at: datetime,
        alerted_price: Decimal,
    ) -> None:
        """Atomically update cooldown state after an alert is emitted."""
        watch = self._watches_by_id.get(watch_id)
        if watch is None:
            raise KeyError(f"Unknown watch_id: {watch_id}")
        watch.last_alerted_at = alerted_at
        watch.last_alerted_price = alerted_price
        watch.alert_count += 1

    def record_quarantine(
        self,
        quote: PriceQuote,
        watch_id: str,
        reason: str,
        recorded_at: datetime,
    ) -> None:
        """Store a quarantined quote for operator inspection."""
        self._quarantined.append(
            QuarantinedQuoteRecord(
                quote=quote,
                watch_id=watch_id,
                reason=reason,
                recorded_at=recorded_at,
            )
        )

    @property
    def quarantined_records(self) -> list[QuarantinedQuoteRecord]:
        """Return a copy of recorded quarantined quote events."""
        return list(self._quarantined)
