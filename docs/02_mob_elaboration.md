# Deliverable 2: Mob Elaboration

## First-Draft User Stories & Acceptance Criteria

| ID | User Story | Acceptance Criteria |
| :--- | :--- | :--- |
| **US-1** | **As a shopper**, I want to create a price watch using a product SKU/URL and a target price or percentage drop, **so that** I am notified only when the deal meets my criteria. | **Given** a valid SKU, positive baseline price, and positive target price (or percentage `0 < p < 100`), **when** I submit the watch, **then** the system stores the watch in `ACTIVE` state and indexes it under the canonical SKU for deduplicated polling. |
| **US-2** | **As a shopper**, I want the system to evaluate incoming price updates against my watch rules and cooldown window, **so that** I never receive duplicate spam alerts for minor fluctuations. | **Given** an `ACTIVE` watch with a 24h cooldown, **when** a verified in-stock price meets the threshold and no alert was sent in the last 24h (or the new price drops ≥5% below `last_alerted_price`), **then** exactly one `AlertEvent` is emitted and `last_alerted_at` is updated. |
| **US-3** | **As a shopper**, I want each alert to include the current price, baseline price, drop percentage, and product link, **so that** I can verify the deal and act immediately. | **Given** an emitted `AlertEvent`, **when** the notification is dispatched, **then** the payload contains product title, current price, baseline price, drop percentage, and timestamp. |
| **US-4** | **As an operator**, I want anomalous price drops (e.g., `$0.00` or `>80%` single-tick drops) quarantined rather than alerted, **so that** parser glitches don't wake up thousands of users. | **Given** a quote that is `<= 0` or drops `> 80%` from `baseline_price`, **when** evaluated, **then** the quote is flagged `QUARANTINE_ANOMALY`, recorded in the quarantine log, and zero alerts are dispatched. |

## Non-Functional Requirements (NFRs)

- **Latency:** End-to-end alert delivery (from price ingestion to notification dispatch) ≤ 30 seconds at p95.
- **Availability:** 99.9% uptime for the watch management API and alert evaluation pipeline.
- **Scalability:** Support 100,000 active watches across 25,000 unique SKUs with deduplicated SKU-level polling.
- **Reliability / Idempotency:** At-least-once event processing with idempotent alert deduplication (no duplicate notifications on worker retries).
- **Financial Precision & Security:** Exact `Decimal` arithmetic for currency; encrypt user notification targets at rest and enforce API rate limits.

## Units of Work (AIDLC Bolts)

1. **Bolt 1 — Watch Management & SKU Deduplication (`pulseprice/store.py`):** Store watches and map multiple user watches onto canonical SKUs.
2. **Bolt 2 — Price Ingestion & Adapter Guard (`pulseprice/ingestion.py`):** Normalize raw retailer prices, reject installment strings, and enforce per-retailer circuit breakers.
3. **Bolt 3 — Price Drop Evaluation Engine (`pulseprice/evaluator.py`):** Pure domain logic evaluating quotes, anomaly guards, thresholds, and cooldown/hysteresis rules.
4. **Bolt 4 — Pipeline & Notification Dispatcher (`pulseprice/pipeline.py`):** Orchestrate quote evaluation, conditional state updates, and notification sink delivery.
5. **Bolt 5 — Observability & CLI Verification (`pulseprice/cli.py`, `PipelineMetrics`):** Track evaluation, quarantine, skip, and circuit-breaker counters.
