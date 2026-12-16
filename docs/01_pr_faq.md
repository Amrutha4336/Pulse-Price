# Deliverable 1: PR/FAQ

## Press Release

**PulsePrice Launches Real-Time, Noise-Free Price Drop Alerts for Online Shoppers**  
*Automated threshold tracking, cooldown protection, and historical context ensure shoppers never miss a genuine deal—or get spammed by fake discounts.*

**SEATTLE, WA — December 2026** — Today, PulsePrice announced the launch of its intelligent Price Drop Alert System, enabling online shoppers to track products across major retailers and receive instant notifications only when prices drop meaningfully below genuine historical baselines.

Shoppers today waste hours manually refreshing product pages or signing up for trackers that either fire hours too late—after limited stock sells out—or spam users with "fake discounts" caused by temporary price spikes right before a sale. Existing browser extensions often lack mobile push support or flood inboxes when a merchant's price fluctuates by a few cents every hour.

PulsePrice solves this with a low-latency event pipeline and a smart **Drop Evaluation Engine**. Shoppers paste a product URL, set either a target price or a minimum percentage drop, and choose their channel (email, push, or webhook). Behind the scenes, PulsePrice normalizes pricing data, filters out transient fluctuations using a rolling 30-day baseline and configurable cooldown windows, and delivers alerts within seconds of a verified price drop.

> "Customers shouldn't have to babysit browser tabs or decode inflated list prices just to buy something at a fair price," said the PulsePrice Product Lead. "Our goal is simple: one timely, trustworthy alert when a deal is actually real."

Getting started takes under 30 seconds: add a product link, set your target threshold (e.g., "Notify me below $150 or at ≥15% off the 30-day median"), and let PulsePrice monitor the rest.

> "I set a 20% drop alert on a pair of studio headphones I'd been eyeing for months," said Maya R., a beta user. "PulsePrice pinged me 12 seconds after the price dropped—with a note showing it was the lowest price in 90 days. I bought it before it sold out."

---

## Customer FAQs

1. **How is PulsePrice different from manually checking deal sites or basic price trackers?**  
   Basic trackers often poll once every few hours and alert on any price change—including temporary $0.50 dips or "discounts" off an artificially inflated MSRP. PulsePrice checks high-velocity items rapidly, validates drops against a 30-day median price, and enforces a cooldown so you only get actionable alerts.
2. **What happens if a product price fluctuates up and down multiple times in one day?**  
   PulsePrice uses hysteresis and a per-watch cooldown window (default: 24 hours). Once an alert fires for a watch, you won't be notified again unless the price drops significantly further (e.g., another 5%) or the cooldown expires.
3. **Do I need to install a browser extension or keep my device on?**  
   No. All monitoring runs in the cloud. You can manage watches from any web browser and receive alerts via email, mobile push, or Slack/Discord webhooks.

## Internal FAQs

1. **How will we handle retailer rate limits, bot detection, and scraping fragility?**  
   We prioritize official affiliate/catalog APIs and structured feeds where available, fall back to polite, rate-limited fetching with per-domain token buckets, and isolate parser adapters behind a normalized `PriceQuote` contract so individual retailer DOM changes do not break the core engine.
2. **What prevents a bad parse (e.g., reading a $19.99/mo installment price instead of a $1,499 laptop) from triggering a mass false-alert storm?**  
   Every ingested quote passes parser-level installment filtering and a core anomaly guard (quarantining non-positive quotes and single-tick drops >80%) before alerts can be emitted, backed by per-adapter circuit breakers.
3. **What are the unit economics at scale if free-tier users track thousands of low-intent items?**  
   We deduplicate polling at the canonical SKU level (`WatchStore.list_tracked_skus`) across all users watching the same product, and tier polling frequency by user plan and price volatility.
