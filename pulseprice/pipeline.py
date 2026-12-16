"""End-to-end PriceAlertPipeline orchestrating evaluation, state updates, and notifications."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol
from uuid import uuid4

from pulseprice.evaluator import evaluate_price_drop
from pulseprice.ingestion import AdapterCircuitBreaker
from pulseprice.models import AlertEvent, EvaluationDecision, PriceQuote
from pulseprice.store import WatchStore


class NotificationSink(Protocol):
    """Output port for delivering AlertEvent notifications."""

    def send(self, event: AlertEvent) -> None:
        """Deliver an AlertEvent to its destination channel."""


class InMemoryNotificationSink:
    """Notification sink that stores dispatched alerts in memory for inspection and testing."""

    def __init__(self) -> None:
        self.sent_events: list[AlertEvent] = []

    def send(self, event: AlertEvent) -> None:
        """Record the emitted AlertEvent."""
        self.sent_events.append(event)


@dataclass
class PipelineMetrics:
    """Operational counters for observability (Bolt 5)."""

    quotes_received: int = 0
    watches_evaluated: int = 0
    alerts_triggered: int = 0
    quotes_quarantined: int = 0
    evaluations_skipped: int = 0
    quotes_blocked_by_circuit_breaker: int = 0
    errors: int = 0
    tripped_retailers: list[str] = field(default_factory=list)


class PriceAlertPipeline:
    """Processes normalized PriceQuotes across deduplicated watches with safety guardrails."""

    def __init__(
        self,
        store: WatchStore,
        sink: NotificationSink,
        circuit_breaker: AdapterCircuitBreaker | None = None,
    ) -> None:
        self._store = store
        self._sink = sink
        self._circuit_breaker = circuit_breaker or AdapterCircuitBreaker()
        self.metrics = PipelineMetrics()

    def process_quote(self, quote: PriceQuote) -> list[AlertEvent]:
        """Evaluate a PriceQuote against all active watches for its SKU and emit AlertEvents."""
        self.metrics.quotes_received += 1

        if self._circuit_breaker.is_open(quote.retailer):
            self.metrics.quotes_blocked_by_circuit_breaker += 1
            return []

        watches = self._store.get_active_watches_for_sku(quote.sku)
        emitted: list[AlertEvent] = []

        for watch in watches:
            self.metrics.watches_evaluated += 1
            try:
                result = evaluate_price_drop(watch, quote)
            except ValueError:
                self.metrics.errors += 1
                continue

            if result.decision == EvaluationDecision.QUARANTINE_ANOMALY:
                self.metrics.quotes_quarantined += 1
                self._store.record_quarantine(
                    quote=quote,
                    watch_id=watch.watch_id,
                    reason=result.reason,
                    recorded_at=quote.observed_at,
                )
                if self._circuit_breaker.record_outcome(
                    quote.retailer, quote.observed_at, is_anomaly=True
                ):
                    if quote.retailer not in self.metrics.tripped_retailers:
                        self.metrics.tripped_retailers.append(quote.retailer)
                continue

            self._circuit_breaker.record_outcome(
                quote.retailer, quote.observed_at, is_anomaly=False
            )

            if result.decision != EvaluationDecision.TRIGGER:
                self.metrics.evaluations_skipped += 1
                continue

            drop_pct = result.drop_percent if result.drop_percent is not None else Decimal("0")
            event = AlertEvent(
                alert_id=f"alt-{uuid4().hex[:10]}",
                watch_id=watch.watch_id,
                user_id=watch.user_id,
                sku=watch.sku,
                retailer=quote.retailer,
                product_title=quote.product_title or quote.sku,
                product_url=quote.product_url,
                current_price=quote.price,
                baseline_price=watch.baseline_price,
                currency=quote.currency,
                drop_percent=drop_pct.quantize(Decimal("0.01")),
                observed_at=quote.observed_at,
                reason=result.reason,
            )
            self._store.record_alert_sent(
                watch_id=watch.watch_id,
                alerted_at=quote.observed_at,
                alerted_price=quote.price,
            )
            self._sink.send(event)
            self.metrics.alerts_triggered += 1
            emitted.append(event)

        return emitted
