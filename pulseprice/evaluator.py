"""Core Bolt 3 module: pure, deterministic price drop evaluation engine."""

from datetime import timedelta
from decimal import Decimal

from pulseprice.models import EvaluationDecision, EvaluationResult, PriceQuote, PriceWatch

ANOMALY_DROP_THRESHOLD = Decimal("80.0")


def _validate_inputs(watch: PriceWatch, quote: PriceQuote) -> None:
    """Validate structural and financial invariants before evaluating a quote."""
    if watch.sku != quote.sku:
        raise ValueError(f"SKU mismatch: watch={watch.sku}, quote={quote.sku}")
    if watch.currency != quote.currency:
        raise ValueError(f"Currency mismatch: watch={watch.currency}, quote={quote.currency}")
    if watch.baseline_price <= 0:
        raise ValueError("Baseline price must be positive")
    if watch.cooldown_hours < 0:
        raise ValueError("Cooldown hours must be non-negative")
    if watch.target_price is None and watch.min_drop_percent is None:
        raise ValueError("Watch must specify target_price or min_drop_percent")
    if watch.target_price is not None and watch.target_price <= 0:
        raise ValueError("Target price must be positive")
    if watch.min_drop_percent is not None and not (Decimal("0") < watch.min_drop_percent < Decimal("100")):
        raise ValueError("min_drop_percent must be strictly between 0 and 100")


def _is_within_cooldown(watch: PriceWatch, quote: PriceQuote) -> bool:
    """Return True if the watch is still inside its cooldown window."""
    if watch.last_alerted_at is None:
        return False
    cooldown_until = watch.last_alerted_at + timedelta(hours=watch.cooldown_hours)
    return quote.observed_at < cooldown_until


def _bypassed_by_hysteresis(watch: PriceWatch, quote: PriceQuote) -> tuple[bool, Decimal]:
    """Check if the quote dropped far enough below the last alerted price to bypass cooldown."""
    if watch.last_alerted_price is None or watch.last_alerted_price <= 0:
        return False, Decimal("0")
    further_drop = ((watch.last_alerted_price - quote.price) / watch.last_alerted_price) * Decimal("100")
    return further_drop >= watch.hysteresis_drop_percent, further_drop


def evaluate_price_drop(watch: PriceWatch, quote: PriceQuote) -> EvaluationResult:
    """Evaluate whether an incoming PriceQuote should trigger an alert for a PriceWatch."""
    _validate_inputs(watch, quote)

    if quote.price <= 0:
        return EvaluationResult(
            decision=EvaluationDecision.QUARANTINE_ANOMALY,
            reason="Non-positive price quote quarantined",
        )

    if not quote.in_stock:
        return EvaluationResult(
            decision=EvaluationDecision.SKIP_OUT_OF_STOCK,
            reason="Item is out of stock",
        )

    drop_pct = ((watch.baseline_price - quote.price) / watch.baseline_price) * Decimal("100")

    if drop_pct > ANOMALY_DROP_THRESHOLD:
        return EvaluationResult(
            decision=EvaluationDecision.QUARANTINE_ANOMALY,
            reason=f"Single-tick drop {drop_pct:.2f}% exceeds {ANOMALY_DROP_THRESHOLD}% anomaly threshold",
            drop_percent=drop_pct,
        )

    meets_target = watch.target_price is not None and quote.price <= watch.target_price
    meets_percent = watch.min_drop_percent is not None and drop_pct >= watch.min_drop_percent

    if not (meets_target or meets_percent):
        return EvaluationResult(
            decision=EvaluationDecision.SKIP_BELOW_THRESHOLD,
            reason="Price does not meet target or percentage drop threshold",
            drop_percent=drop_pct,
        )

    if _is_within_cooldown(watch, quote):
        bypassed, further_drop = _bypassed_by_hysteresis(watch, quote)
        if bypassed:
            return EvaluationResult(
                decision=EvaluationDecision.TRIGGER,
                reason=f"Further drop of {further_drop:.2f}% bypassed cooldown",
                drop_percent=drop_pct,
            )
        return EvaluationResult(
            decision=EvaluationDecision.SKIP_COOLDOWN,
            reason="Watch is within cooldown window",
            drop_percent=drop_pct,
        )

    return EvaluationResult(
        decision=EvaluationDecision.TRIGGER,
        reason="Alert threshold satisfied",
        drop_percent=drop_pct,
    )
