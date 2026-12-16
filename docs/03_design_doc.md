# Deliverable 3: Design Doc

## Problem Statement
Users need timely, accurate notifications when tracked product prices drop below personalized thresholds, without incurring high scraping costs from duplicate per-user polling or suffering alert fatigue from noisy price oscillations and parser errors.

## Requirements Summary
- **Functional:** Manage user price watches, deduplicate SKU polling, validate and evaluate price quotes, enforce cooldown/hysteresis, quarantine anomalies, and dispatch notifications.
- **Non-Functional:** p95 alert latency ≤ 30s, idempotent delivery, strict anomaly filtering, horizontal scaling to 100k+ watches, and predictable infrastructure cost.

## Architectural Options & Trade-Offs

- **Option A — Event-Driven Serverless Pipeline (AWS Lambda + SQS/EventBridge + DynamoDB):**  
  EventBridge triggers adaptive SKU-poll Lambdas; normalized `PriceQuote` messages flow into SQS; evaluator Lambdas query DynamoDB (watches indexed by `SKU`) and emit `AlertEvent` messages to SNS/SQS notification workers.
- **Option B — Monolithic Container Service with Polling Workers (ECS Fargate + PostgreSQL + Redis):**  
  A single FastAPI service on ECS handles REST APIs, runs an internal Celery/APScheduler worker pool reading due SKUs from PostgreSQL, evaluates watches in-process, and sends notifications via Redis queues.

| Dimension | Option A: Event-Driven Serverless | Option B: Containerized Monolith + Postgres |
| :--- | :--- | :--- |
| **Cost** | **Pay-per-invocation**; near-zero idle cost at low traffic, scales linearly with polling volume. | **Fixed baseline cost** (always-on ECS tasks + RDS instance), more cost-effective only at sustained high utilization. |
| **Latency** | **Low burst latency** via SQS/Lambda (~100–500 ms), occasional cold starts. | **Consistent sub-50 ms** in-process evaluation and DB queries with zero cold starts. |
| **Complexity** | **Higher distributed complexity**: requires IAM, SQS DLQs, idempotency keys, and distributed tracing. | **Lower initial complexity**: single codebase, ACID transactions in Postgres, simpler local debugging. |
| **Operational Overhead** | **Low infra maintenance** (managed scaling, no OS/DB patching), though replay/debugging spans multiple queues. | **Moderate-to-high overhead**: requires managing RDS scaling/connection pools, ECS auto-scaling, and queue backpressure. |

## Chosen Architecture: Option A (Event-Driven Serverless Pipeline)

Option A is selected for PulsePrice because:
1. **Decoupling:** Brittle external retailer scraping is isolated from core evaluation and notification delivery via normalized `PriceQuote` events.
2. **Resilience & Backpressure:** SQS queues + DLQs absorb flash-sale bursts and isolate downstream email/push provider rate limits.
3. **Low Operational Burden:** No database connection-pool exhaustion or cluster sizing required for a small engineering team.

```text
[Watch API] ---> [WatchStore / DynamoDB (Indexed by SKU)]
                        ^
[Ingestion / Adapters]  | (Lookup active watches by SKU)
        |               |
  (PriceQuote)          |
        v               |
[Circuit Breaker] -> [Drop Evaluator] -> [Notification Sink / SNS]
                          |
                 (QUARANTINE_ANOMALY)
                          v
                  [Quarantine Log / DLQ]
```

## Risks & Mitigations
1. **Scraper IP Blocks / Retailer DOM Changes:** Per-domain rate limiting, installment-text rejection (`parse_retailer_price`), and per-adapter `AdapterCircuitBreaker` halting ingestion if anomaly rate exceeds 5%.
2. **Hot-Partition Bottleneck on Viral SKUs:** Deduplicated SKU polling and sharded watch keys if any SKU exceeds 1,000 active watches.
3. **Duplicate Alerts on At-Least-Once Delivery:** Atomic state update of `last_alerted_at` / `last_alerted_price` (`record_alert_sent`) before/alongside dispatch.
