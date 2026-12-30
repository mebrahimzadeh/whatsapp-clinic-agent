# Case study — Persian WhatsApp booking/support agent

**Problem.** Patients and customers ask repetitive questions on WhatsApp;
booking, reminders and CRM entry are manual, and sensitive cases reach staff
late.

**What was built.** A Persian agent on a WhatsApp simulator: knowledge-
grounded FAQ, calendar booking with explicit confirmation and database-level
slot-conflict protection, cancel/reschedule, reminder outbox, CRM leads for a
dealership mode on the same engine, staff dashboard, and human handoff with
Persian summaries.

**Tools/stack.** Python 3.12, FastAPI, SQLite locally (PostgreSQL 16 + Redis
in Compose), deterministic mock LLM/ASR adapters, Docker, pytest, CI.

**My role.** Designed and built the whole path: data model, state machine,
safety gates, API, simulator UI, evaluation.

**Result/metrics.** On 60 labeled synthetic conversations: intent accuracy
1.00, booking completion 1.00, sensitive handoff 1.00, FAQ grounded 1.00,
zero slot conflicts, reminders 25/25, p95 ~1 ms with the mock. These prove
contract and guardrail behaviour, not real-world generalization.

**Safety and handoff design.** Sensitive medical messages, complaints, human
requests and low-confidence cases always go to staff; the agent never
diagnoses or invents prices/stock; bookings need explicit confirmation.

**Limitations.** Mock WhatsApp/CRM adapters, no real sending, light RTL page
instead of Next.js, Compose not executed in the build environment.
