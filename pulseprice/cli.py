"""Runnable CLI demonstration of PulsePrice end-to-end behavior."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pulseprice.ingestion import AdapterCircuitBreaker, build_quote
from pulseprice.models import PriceWatch
from pulseprice.pipeline import InMemoryNotificationSink, PriceAlertPipeline
from pulseprice.store import WatchStore


def run_demo() -> None:
    """Execute a short end-to-end scenario demonstrating alerts, cooldowns, and COE guards."""
    store = WatchStore()
    sink = InMemoryNotificationSink()
    breaker = AdapterCircuitBreaker(window_minutes=5, max_anomaly_rate=0.05, min_samples=3)
    pipeline = PriceAlertPipeline(store=store, sink=sink, circuit_breaker=breaker)

    t0 = datetime(2026, 12, 16, 14, 0, tzinfo=timezone.utc)

    store.add_watch(
        PriceWatch(
            watch_id="w-maya",
            user_id="user-maya",
            sku="HEADPHONES-XM6",
            currency="USD",
            baseline_price=Decimal("350.00"),
            target_price=Decimal("280.00"),
            min_drop_percent=Decimal("20.0"),
        )
    )
    store.add_watch(
        PriceWatch(
            watch_id="w-alex",
            user_id="user-alex",
            sku="HEADPHONES-XM6",
            currency="USD",
            baseline_price=Decimal("350.00"),
            target_price=Decimal("260.00"),
        )
    )

    print("=== PulsePrice Demo ===")
    print(f"Tracked SKUs (deduplicated): {store.list_tracked_skus()}")

    # 1. Valid 22.86% drop -> triggers Maya (<=280), skips Alex (>260)
    q1 = build_quote(
        sku="HEADPHONES-XM6",
        retailer="RetailerA",
        raw_price="$270.00",
        observed_at=t0,
        product_title="Studio Wireless Headphones XM6",
        product_url="https://example.com/xm6",
    )
    if q1:
        pipeline.process_quote(q1)

    # 2. Minor oscillation 1h later -> Maya suppressed by cooldown
    q2 = build_quote(
        sku="HEADPHONES-XM6",
        retailer="RetailerA",
        raw_price="$268.00",
        observed_at=t0 + timedelta(hours=1),
        product_title="Studio Wireless Headphones XM6",
        product_url="https://example.com/xm6",
    )
    if q2:
        pipeline.process_quote(q2)

    # 3. Installment text rejected at parser layer (COE AI-3)
    installment_quote = build_quote(
        sku="HEADPHONES-XM6",
        retailer="RetailerX",
        raw_price="$19.99/mo",
        observed_at=t0 + timedelta(hours=2),
    )
    print(f"Installment parse rejected cleanly: {installment_quote is None}")

    # 4. Bad unlabelled $19.99 price quarantined by evaluator (>80% drop guard, COE AI-1)
    q_bad = build_quote(
        sku="HEADPHONES-XM6",
        retailer="RetailerX",
        raw_price="$19.99",
        observed_at=t0 + timedelta(hours=2, minutes=1),
    )
    if q_bad:
        pipeline.process_quote(q_bad)

    print(f"Alerts sent: {len(sink.sent_events)}")
    for alert in sink.sent_events:
        print(
            f"  -> [{alert.user_id}] {alert.product_title}: "
            f"${alert.current_price} (-{alert.drop_percent}% off ${alert.baseline_price})"
        )
    print(f"Quarantined quotes: {len(store.quarantined_records)}")
    print(f"Pipeline metrics: {pipeline.metrics}")


if __name__ == "__main__":
    run_demo()
