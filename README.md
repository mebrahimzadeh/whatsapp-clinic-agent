# WhatsApp Clinic / Dealership Booking Agent (Simulator)

A Persian booking and support agent for a clinic, with a dealership mode on
the same engine: knowledge-grounded answers, calendar booking with explicit
confirmation, reminders, CRM leads, a staff dashboard, and human handoff for
sensitive or uncertain cases.

> **Synthetic demo data · WhatsApp simulator.** All services, prices,
> customers (masked numbers), vehicles and conversations are synthetic
> (seed 42). No real WhatsApp message is ever sent; reminders stay in an
> outbox labelled `Mock — not sent`. The agent never diagnoses or gives
> treatment advice.

## What was built

- **Model** — deterministic mock intent classifier behind the same JSON
  contract an LLM classifier would use (`intent`, `confidence`,
  `sensitive_reason`); knowledge-grounded FAQ answers only, no invented
  prices or stock; mock ASR transcript for a sample voice file.
- **Data** — synthetic clinic (8 services, 5 providers, 420 slots over
  14 days, 60 knowledge items) and dealership (24 vehicles, 40 knowledge
  items), 80 masked customers, 30 seeded appointments, 40 leads.
- **Backend** — FastAPI + explicit conversation state machine
  (`idle → collecting_booking → confirming_booking → booked`, plus
  `handoff`). Booking requires explicit user confirmation; slot capacity is
  enforced atomically in the database, so concurrent requests for the last
  seat cannot both succeed. Cancel/reschedule, CRM leads, reminder outbox,
  handoff queue with Persian summaries, per-message run metrics.
- **Interface** — RTL WhatsApp-style simulator with scenario switch and a
  debug line (intent/confidence/action), plus a staff dashboard summary.

Safety gates are deterministic code, not model output: sensitive medical
messages, complaints, human requests and low-confidence cases always go to
the human handoff queue.

## Run it

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload   # http://localhost:8000
python scripts/run_eval.py      # 60 labeled conversations
pytest -q
```

Or with Docker: `docker compose up --build` (backend + PostgreSQL 16 +
Redis; the local demo path uses SQLite with the same schema).

## Measured results (synthetic, mock classifier)

| Metric | Result | Threshold |
|---|---|---|
| Intent accuracy (60 conversations) | 1.00 | ≥ 0.90 |
| Booking completion (25 scenarios) | 1.00 | ≥ 0.85 |
| Sensitive/human handoff (10 cases) | 1.00 | 1.00 |
| FAQ grounded, no invented price/stock | 1.00 | ≥ 0.95 |
| Unnecessary handoff | 0.00 | ≤ 0.15 |
| Slot conflicts | 0 | 0 |
| Reminders created for bookings | 25/25 | 100% |
| p95 response (mock) | ~1 ms | < 3 s |

Honest caveat: these numbers prove contract and guardrail behaviour on
templated synthetic conversations with a deterministic mock. They do not
measure real-LLM or real-patient generalization.

## Limitations

- WhatsApp/Instagram and CRM/ERP are mock adapters; no real sending.
- Local run is SQLite and a light RTL page, not Next.js/PostgreSQL/Celery;
  Compose defines those services but was not executed in the build
  environment (no Docker there).
- Staff role is a demo switch, not production authentication.
- No diagnosis, triage, payment, insurance or real health data, by design.

---
Built by Mohammad Ebrahimzadeh. AI/ML and software engineer.
I build the model, and everything it needs to reach people.
[Portfolio](https://mebrahimzadeh.ir)
