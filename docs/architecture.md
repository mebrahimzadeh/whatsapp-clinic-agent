# Architecture

WhatsApp simulator UI → FastAPI conversation API → deterministic state
machine (intent classification behind an LLM-shaped JSON contract, mock in
CI) → knowledge base / calendar / CRM tables → safety + confidence gate →
human handoff queue; reminders go to a mock outbox. Booking state lives in
the database, never only in the model. Slot capacity is enforced with an
atomic conditional UPDATE. See README for the measured evaluation and
limitations. Synthetic demo data only; no real message is sent.
