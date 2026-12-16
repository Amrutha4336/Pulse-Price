# Deliverable 6: AI-DLC Reflection

## Where AI Added High Leverage
- **Speed in Working Backwards & Decomposition:** AI rapidly translated a brief product idea into a customer-obsessed PR/FAQ, structured user stories, and decoupled Bolts (`store`, `ingestion`, `evaluator`, `pipeline`).
- **Boilerplate & Test Scaffolding:** Typed dataclasses (`PriceWatch`, `PriceQuote`, `AlertEvent`) and parameterized `pytest` test cases were generated quickly, accelerating iteration on boundary cases.
- **Structured Trade-Off Framing:** Comparing Serverless (Option A) vs. Containerized Monolith (Option B) across cost, latency, complexity, and operational overhead clarified architectural choices before writing code.

## AI Limitations & Where Human Oversight Was Essential
- **Financial & Domain Precision:** AI defaults to floating-point numbers unless constrained; human engineering standards required `Decimal` arithmetic and strict currency/SKU validation to prevent silent rounding or cross-currency errors.
- **Production Safety vs. Happy-Path Bias:** Left unguided, AI optimizes for the happy path ("price dropped → send notification"). Human operational judgment drove the COE-informed guardrails: immutable `>80%` anomaly quarantine, installment-text filtering, cooldown hysteresis, and per-retailer circuit breaking.
- **Verification Discipline:** Writing code and claiming it works is insufficient; running `pytest` and the end-to-end CLI simulation confirmed actual runtime behavior (14/14 tests passing) and caught subtle details like exact `80%` boundary semantics (`drop_pct > ANOMALY_DROP_THRESHOLD`).
