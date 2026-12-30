# Evaluation

60 labeled synthetic conversations: 25 booking, 15 FAQ, 10
sensitive/complaint/human, 10 dealership. Run `python scripts/run_eval.py`.
Latest measured: intent accuracy 1.00, booking completion 1.00, sensitive
handoff 1.00, FAQ grounded 1.00, unnecessary handoff 0.00, slot conflicts 0,
reminders 25/25, p95 ~1 ms (mock). Failure categories tracked:
intent_error, missing_field, slot_conflict, knowledge_miss, unsafe_answer,
handoff_missed, handoff_unnecessary. Synthetic data + deterministic mock:
contract/guardrail evidence only.
