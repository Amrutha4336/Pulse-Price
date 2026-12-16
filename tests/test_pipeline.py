"""Integration tests for WatchStore, ingestion guards, circuit breaker, and pipeline."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pulseprice.ingestion import AdapterCircuitBreaker, build_quote, parse_retailer_price
from pulseprice.models import PriceQuote, PriceWatch
from pulseprice.pipeline import InMemoryNotificationSink, PriceAlertPipeline
from pulseprice.store import WatchStore

T0 = datetime(2026, 12, 16, 14, 0, tzinfo=timezone.utc)


def test_parser_rejects_installment_and_financing_text():
    assert parse_retailer_price("$19.99/mo") is None
    assert parse_retailer_price("$45 per month financing") is None
    assert parse_retailer_price("$1,299.00") == (Decimal("1299.00"), "USD")
    assert parse_retailer_price("EUR 499.50") == (Decimal("499.50"), "EUR")


def test_pipeline_deduplicates_sku_and_enforces_cooldown_per_watch():
    store = WatchStore()
    sink = InMemoryNotificationSink()
    pipeline = PriceAlertPipeline(store=store, sink=sink)

    store.add_watch(
        PriceWatch(
            watch_id="w-1",
            user_id="u-1",
            sku="LAPTOP-1",
            currency="USD",
            baseline_price=Decimal("1000.00"),
            target_price=Decimal("850.00"),
        )
    )
    store.add_watch(
        PriceWatch(
            watch_id="w-2",
            user_id="u-2",
            sku="LAPTOP-1",
            currency="USD",
            baseline_price=Decimal("1000.00"),
            target_price=Decimal("750.00"),
        )
    )

    assert store.list_tracked_skus() == ["LAPTOP-1"]

    q1 = build_quote("LAPTOP-1", "RetailerA", "$800.00", T0, product_title="Pro Laptop")
    assert q1 is not None
    events = pipeline.process_quote(q1)
    assert len(events) == 1
    assert events[0].watch_id == "w-1"
    assert store.get_watch("w-1").alert_count == 1
    assert store.get_watch("w-2").alert_count == 0

    # Second quote 30 minutes later at $795 -> w-1 in cooldown, w-2 still above target
    q2 = build_quote("LAPTOP-1", "RetailerA", "$795.00", T0 + timedelta(minutes=30))
    assert q2 is not None
    assert pipeline.process_quote(q2) == []
    assert len(sink.sent_events) == 1


def test_circuit_breaker_trips_on_high_anomaly_rate():
    store = WatchStore()
    sink = InMemoryNotificationSink()
    breaker = AdapterCircuitBreaker(window_minutes=5, max_anomaly_rate=0.05, min_samples=3)
    pipeline = PriceAlertPipeline(store=store, sink=sink, circuit_breaker=breaker)

    store.add_watch(
        PriceWatch(
            watch_id="w-1",
            user_id="u-1",
            sku="LAPTOP-1",
            currency="USD",
            baseline_price=Decimal("1499.00"),
            target_price=Decimal("1200.00"),
        )
    )

    for i in range(3):
        bad_quote = PriceQuote(
            sku="LAPTOP-1",
            retailer="RetailerX",
            price=Decimal("19.99"),
            currency="USD",
            in_stock=True,
            observed_at=T0 + timedelta(seconds=i * 10),
        )
        assert pipeline.process_quote(bad_quote) == []

    assert breaker.is_open("RetailerX")
    assert "RetailerX" in pipeline.metrics.tripped_retailers
    assert len(sink.sent_events) == 0
    assert len(store.quarantined_records) == 3

    # Subsequent quotes from RetailerX are blocked immediately before evaluation
    next_quote = PriceQuote(
        sku="LAPTOP-1",
        retailer="RetailerX",
        price=Decimal("1100.00"),
        currency="USD",
        in_stock=True,
        observed_at=T0 + timedelta(minutes=1),
    )
    assert pipeline.process_quote(next_quote) == []
    assert pipeline.metrics.quotes_blocked_by_circuit_breaker == 1
