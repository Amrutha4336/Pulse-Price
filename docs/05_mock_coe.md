# Deliverable 5: Mock COE (Correction of Error)

## Incident Summary
**COE-2026-0412: Mass False-Positive Alert Storm Triggered by Retailer Parser Fallback**  
- **Severity:** SEV-2  
- **Date:** December 10, 2026  
- **Duration:** 47 minutes (14:05 UTC – 14:52 UTC)  
- **Customer Impact:** 18,420 shoppers received false "90–99% OFF" price drop notifications for 1,140 electronic products; 1,900 users unsubscribed from notifications, and downstream email provider rate limits delayed legitimate alerts by up to 22 minutes.

## Timeline (UTC)
- **14:02** — Retailer X deployed an A/B markup change moving the primary product price into a new CSS selector and leaving a `"Monthly Installment: $19.99"` badge inside the legacy selector.
- **14:05** — Retailer X scraper adapter fell back to the legacy selector, emitting `PriceQuote` events showing `$19.99` for laptops normally priced at `$1,499`.
- **14:06** — Anomaly threshold in production had been temporarily bypassed via an environment flag during a Black Friday clearance test two weeks prior and never re-enabled.
- **14:08** — Drop Evaluator processed 1,140 SKUs and fanned out 18,420 `AlertEvent` messages into the notification SNS topic.
- **14:14** — On-call engineer paged by `NotificationQueueDepthHigh` and `EmailProvider429Spike` alarms.
- **14:21** — On-call identified Retailer X adapter as the source and disabled the Retailer X ingestion schedule (mitigation).
- **14:35** — Flushed backlog of poisoned `PriceQuote` messages from SQS to DLQ and re-enabled strict anomaly quarantine flag.
- **14:52** — Legitimate notification queue drained; incident resolved.

## 5 Whys Root Cause Analysis
1. **Why did 18,420 users receive false price-drop notifications?**  
   Because the Drop Evaluator emitted `TRIGGER` events for `$1,499` items quoted at `$19.99` (>98% single-tick drop).
2. **Why did the Drop Evaluator accept and trigger on a >98% single-tick drop?**  
   Because the `ANOMALY_DROP_THRESHOLD` guard was disabled via a runtime feature flag (`DISABLE_ANOMALY_GUARD=true`) and no hard floor existed in code.
3. **Why was `DISABLE_ANOMALY_GUARD=true` still active in production?**  
   Because an engineer toggled it during a prior promotional test and there was no TTL on the override flag or automated alarm alerting when safety guards are disabled.
4. **Why did the scraper emit `$19.99` instead of failing cleanly when Retailer X changed its page?**  
   Because the adapter's CSS selector matched a sibling financing-installment element (`$19.99/mo`) without verifying price-label context or rejecting ambiguous matches.
5. **Why wasn't the selector drift caught before reaching production alerts?**  
   Because there was no canary validation comparing scraped prices against the SKU's 30-day median prior to publishing quotes, nor a circuit breaker halting an adapter when >5% of its quotes trigger anomalies in a 5-minute window.

## Preventive Action Items (Implemented in Codebase)

| ID | Action Item | Type | Owner | Status / Implementation |
| :--- | :--- | :--- | :--- | :--- |
| **AI-1** | Remove runtime bypass of `ANOMALY_DROP_THRESHOLD`; enforce >80% single-tick drop quarantine as an immutable invariant. | Prevent | Core Engine Team | Implemented in `pulseprice/evaluator.py` |
| **AI-2** | Add per-adapter `AdapterCircuitBreaker`: auto-pause ingestion for a retailer if >5% of quotes in a 5-minute window are quarantined. | Mitigate | Ingestion Team | Implemented in `pulseprice/ingestion.py` & `pipeline.py` |
| **AI-3** | Reject elements containing installment/financing terms (`/mo`, `per month`, `monthly`, `financing`). | Prevent | Ingestion Team | Implemented in `parse_retailer_price` (`pulseprice/ingestion.py`) |
| **AI-4** | Add `QuarantinedQuoteRateHigh` alarm + PagerDuty alert whenever safety guardrails trip. | Detect | Observability / On-Call | Counter exposed in `PipelineMetrics.quotes_quarantined` & `tripped_retailers` |
