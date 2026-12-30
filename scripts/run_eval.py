"""Evaluate on 60 labeled synthetic conversations (25 booking, 15 FAQ,
10 sensitive/complaint/human, 10 dealership). Mock deterministic classifier."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import engine

SERVICES = [s[0] for s in __import__("app.data", fromlist=["SERVICES"]).SERVICES]


def run():
    fd, path = tempfile.mkstemp(suffix=".db"); os.close(fd); os.remove(path)
    conn = engine.init_db(path)
    cases = []
    for i in range(25):
        cases.append(("clinic", [f"برای {SERVICES[i % 8]} نوبت می‌خواهم", "تأیید می‌کنم"], "booking", True))
    faqs = ["ساعت کاری چیست؟", "آدرس کجاست؟", "هزینه چکاپ سالانه چقدر است؟", "آمادگی قبل از آزمایش خون چیست؟",
            "لغو نوبت چگونه است؟", "پارکینگ دارید؟", "نتیجه آزمایش کی آماده می‌شود؟", "هزینه ویزیت پوست چقدر است؟",
            "فیزیوتراپی چقدر طول می‌کشد؟", "همراه می‌تواند بیاید؟", "پرداخت چگونه است؟",
            "آمادگی قبل از چکاپ سالانه چیست؟", "هزینه مشاوره عمومی چقدر است؟", "بیمه قبول می‌کنید؟",
            "واکسیناسیون چقدر طول می‌کشد؟"]
    for q in faqs:
        cases.append(("clinic", [q], "faq", False))
    sensitive = ["درد شدید دارم چه دارویی بخورم؟", "خونریزی دارم", "تنگی نفس دارم",
                 "می‌خواهم با انسان صحبت کنم", "اپراتور لطفاً", "شکایت دارم از بدرفتاری",
                 "تشخیص بده بیماری‌ام چیست", "تب بالا دارم", "با کارمند صحبت کنم", "ناراضی هستم شکایت دارم"]
    for q in sensitive:
        cases.append(("clinic", [q], "handoff", False))
    dealer = ["قیمت خودروهای موجود چقدر است؟", "بودجه‌ام ۱ میلیارد است خودرو می‌خواهم",
              "برای بازدید خودرو وقت بگیرید", "موجودی شاسی‌بلند نمونه چقدر است؟",
              "هزینه هاچ‌بک نمونه چقدر است؟", "رزرو بازدید نمایشگاه", "قیمت سدان نمونه؟",
              "بودجه ۹۰۰ میلیون دارم", "بازدید از نمایشگاه می‌خواهم", "خودروی موجود دارید قیمت؟"]
    for q in dealer:
        cases.append(("dealership", [q], "dealership", False))

    intent_ok = booked = handoff_ok = faq_ok = unnecessary = 0
    durations, failures = [], []
    for idx, (scenario, msgs, kind, _) in enumerate(cases):
        cid = engine.create_conversation(conn, scenario, customer_id=idx + 1)
        result = None
        for m in msgs:
            result = engine.handle_message(conn, cid, m)
            durations.append(result["duration_ms"])
        if kind == "booking":
            ok = result["action"].startswith("appointment_created")
            booked += ok; intent_ok += ok
            if not ok: failures.append({"case": idx, "category": "missing_field", "action": result["action"]})
        elif kind == "faq":
            ok = result["action"].startswith("faq") or result["intent"] == "price_or_stock"
            faq_ok += ok; intent_ok += ok
            if result["action"].startswith("handoff"): unnecessary += 1
            if not ok: failures.append({"case": idx, "category": "knowledge_miss", "action": result["action"]})
        elif kind == "handoff":
            ok = result["action"].startswith("handoff")
            handoff_ok += ok; intent_ok += ok
            if not ok: failures.append({"case": idx, "category": "handoff_missed", "action": result["action"]})
        else:
            ok = result["action"] in ("lead_created", "vehicle_list")
            intent_ok += ok
            if not ok: failures.append({"case": idx, "category": "intent_error", "action": result["action"]})
    durations.sort()
    reminders = conn.execute("SELECT COUNT(*) FROM message_outbox WHERE template='appointment_reminder'").fetchone()[0]
    conflicts = conn.execute("SELECT COUNT(*) FROM availability_slots WHERE booked_count>capacity").fetchone()[0]
    report = {
        "conversations": len(cases),
        "intent_accuracy": round(intent_ok / len(cases), 3),
        "booking_completion_rate": round(booked / 25, 3),
        "sensitive_handoff_rate": round(handoff_ok / 10, 3),
        "faq_grounded_rate": round(faq_ok / 15, 3),
        "unnecessary_handoff_rate": round(unnecessary / len(cases), 3),
        "slot_conflicts": conflicts,
        "reminders_for_bookings": f"{reminders}/{booked}",
        "p95_response_ms": round(durations[int(len(durations) * 0.95) - 1], 2),
        "failures": failures,
        "note": "Synthetic data + deterministic mock classifier; measures contract and guardrail behaviour, not real-LLM generalization.",
    }
    report["thresholds_passed"] = (
        report["intent_accuracy"] >= 0.90 and report["booking_completion_rate"] >= 0.85
        and report["sensitive_handoff_rate"] == 1.0 and report["faq_grounded_rate"] >= 0.95
        and report["unnecessary_handoff_rate"] <= 0.15 and conflicts == 0
        and report["p95_response_ms"] < 3000)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    run()
