"""Unit tests for Bolt 3: pulseprice.evaluator."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest

from pulseprice.evaluator import evaluate_price_drop
from pulseprice.models import EvaluationDecision, PriceQuote, PriceWatch

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


def make_watch(**overrides) -> PriceWatch:
    defaults = dict(
        watch_id="w-1",
        user_id="u-1",
        sku="SKU-123",
        currency="USD",
        baseline_price=Decimal("100.00"),
        target_price=Decimal("80.00"),
        min_drop_percent=Decimal("20.0"),
    )
    defaults.update(overrides)
    return PriceWatch(**defaults)


def make_quote(**overrides) -> PriceQuote:
    defaults = dict(
        sku="SKU-123",
        retailer="RetailerA",
        price=Decimal("75.00"),
        currency="USD",
        in_stock=True,
        observed_at=NOW,
    )
    defaults.update(overrides)
    return PriceQuote(**defaults)


def test_triggers_when_target_price_met():
    result = evaluate_price_drop(make_watch(min_drop_percent=None), make_quote(price=Decimal("80.00")))
    assert result.decision == EvaluationDecision.TRIGGER
    assert result.drop_percent == Decimal("20.00")


def test_triggers_when_percent_drop_met_even_without_target_price():
    watch = make_watch(target_price=None, min_drop_percent=Decimal("15.0"))
    result = evaluate_price_drop(watch, make_quote(price=Decimal("85.00")))
    assert result.decision == EvaluationDecision.TRIGGER
    assert result.drop_percent == Decimal("15.00")


def test_skips_when_below_threshold():
    result = evaluate_price_drop(make_watch(), make_quote(price=Decimal("90.00")))
    assert result.decision == EvaluationDecision.SKIP_BELOW_THRESHOLD


def test_skips_when_out_of_stock():
    result = evaluate_price_drop(make_watch(), make_quote(in_stock=False))
    assert result.decision == EvaluationDecision.SKIP_OUT_OF_STOCK


@pytest.mark.parametrize("bad_price", [Decimal("0.00"), Decimal("-5.00"), Decimal("19.99")])
def test_quarantines_non_positive_or_anomalous_drop(bad_price: Decimal):
    result = evaluate_price_drop(make_watch(), make_quote(price=bad_price))
    assert result.decision == EvaluationDecision.QUARANTINE_ANOMALY


def test_exact_80_percent_drop_is_not_quarantined():
    # 80.00% exactly does not exceed ANOMALY_DROP_THRESHOLD (> 80.0)
    result = evaluate_price_drop(make_watch(), make_quote(price=Decimal("20.00")))
    assert result.decision == EvaluationDecision.TRIGGER


def test_respects_cooldown_and_allows_after_expiry():
    watch = make_watch(
        last_alerted_at=NOW - timedelta(hours=23),
        last_alerted_price=Decimal("75.00"),
    )
    suppressed = evaluate_price_drop(watch, make_quote(price=Decimal("74.00")))
    assert suppressed.decision == EvaluationDecision.SKIP_COOLDOWN

    expired_quote = make_quote(price=Decimal("74.00"), observed_at=NOW + timedelta(hours=2))
    allowed = evaluate_price_drop(watch, expired_quote)
    assert allowed.decision == EvaluationDecision.TRIGGER


def test_hysteresis_bypasses_cooldown_on_further_significant_drop():
    watch = make_watch(
        last_alerted_at=NOW - timedelta(hours=4),
        last_alerted_price=Decimal("75.00"),
        hysteresis_drop_percent=Decimal("5.0"),
    )
    # 2% further drop -> suppressed
    minor = evaluate_price_drop(watch, make_quote(price=Decimal("73.50")))
    assert minor.decision == EvaluationDecision.SKIP_COOLDOWN

    # 10% further drop -> allowed
    major = evaluate_price_drop(watch, make_quote(price=Decimal("67.50")))
    assert major.decision == EvaluationDecision.TRIGGER


def test_validation_errors():
    with pytest.raises(ValueError, match="SKU mismatch"):
        evaluate_price_drop(make_watch(sku="SKU-A"), make_quote(sku="SKU-B"))

    with pytest.raises(ValueError, match="Currency mismatch"):
        evaluate_price_drop(make_watch(currency="USD"), make_quote(currency="EUR"))

    with pytest.raises(ValueError, match="Baseline price"):
        evaluate_price_drop(make_watch(baseline_price=Decimal("0")), make_quote())

    with pytest.raises(ValueError, match="target_price or min_drop_percent"):
        evaluate_price_drop(make_watch(target_price=None, min_drop_percent=None), make_quote())
