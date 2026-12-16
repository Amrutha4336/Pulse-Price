# PulsePrice — Real-Time Price Drop Alert System

Amazon SDLC & AI-DLC Intern Assignment implementation and deliverables.

## Project Structure

- `pulseprice/`
  - `models.py` — Domain contracts (`PriceWatch`, `PriceQuote`, `AlertEvent`, `EvaluationDecision`, `EvaluationResult`)
  - `evaluator.py` — Core Bolt 3 engine (`evaluate_price_drop`) with `Decimal` precision, anomaly quarantine (>80% drop), cooldown windows, and hysteresis bypass
  - `store.py` — In-memory `WatchStore` with canonical SKU deduplication and quarantine logging
  - `ingestion.py` — `parse_retailer_price` (installment/financing rejection) and `AdapterCircuitBreaker`
  - `pipeline.py` — `PriceAlertPipeline` orchestrating ingestion, evaluation, state updates, metrics, and alert dispatch
  - `cli.py` — End-to-end runnable demo
- `tests/`
  - `test_evaluator.py` — Unit tests for `evaluate_price_drop`
  - `test_pipeline.py` — Integration tests for deduplication, parser guards, and circuit breaker
- `docs/`
  - `01_pr_faq.md` — Deliverable 1: PR/FAQ
  - `02_mob_elaboration.md` — Deliverable 2: Mob Elaboration
  - `03_design_doc.md` — Deliverable 3: Design Doc (Option A vs. Option B)
  - `04_bolt_log.md` — Deliverable 4: Coding Unit & Plan-Execute Bolt Log
  - `05_mock_coe.md` — Deliverable 5: Mock COE (5 Whys & Preventive Actions)
  - `06_reflection.md` — Deliverable 6: AI-DLC Reflection

## Quickstart

```bash
pytest -v
python -m pulseprice.cli
```
