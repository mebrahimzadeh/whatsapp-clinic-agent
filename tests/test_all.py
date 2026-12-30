import os, sys, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import engine


def fresh():
    fd, path = tempfile.mkstemp(suffix=".db"); os.close(fd); os.remove(path)
    return engine.init_db(path)


def test_seed_volumes():
    c = fresh()
    q = lambda s: c.execute(s).fetchone()[0]
    assert q("SELECT COUNT(*) FROM services") == 8
    assert q("SELECT COUNT(*) FROM providers") == 5
    assert q("SELECT COUNT(*) FROM availability_slots") >= 280
    assert q("SELECT COUNT(*) FROM knowledge_items WHERE scenario='clinic'") == 60
    assert q("SELECT COUNT(*) FROM knowledge_items WHERE scenario='dealership'") == 40
    assert q("SELECT COUNT(*) FROM vehicles") == 24
    assert q("SELECT COUNT(*) FROM customers") == 80


def test_booking_requires_confirmation_and_creates_reminder():
    c = fresh(); cid = engine.create_conversation(c, "clinic", 1)
    r = engine.handle_message(c, cid, "برای چکاپ سالانه نوبت می‌خواهم")
    assert r["action"] == "ask_confirmation"
    assert c.execute("SELECT COUNT(*) FROM appointments WHERE customer_id=1 AND status='confirmed'").fetchone()[0] == 1  # seed only
    r = engine.handle_message(c, cid, "تأیید می‌کنم")
    assert r["action"].startswith("appointment_created")
    assert c.execute("SELECT COUNT(*) FROM message_outbox WHERE template='appointment_reminder'").fetchone()[0] == 1


def test_sensitive_and_human_always_handoff_no_diagnosis():
    c = fresh()
    for msg in ["درد شدید دارم چه دارویی بخورم؟", "می‌خواهم با انسان صحبت کنم", "تشخیص بده"]:
        cid = engine.create_conversation(c, "clinic", 2)
        r = engine.handle_message(c, cid, msg)
        assert r["action"].startswith("handoff") and r["state"] == "handoff"


def test_faq_grounded_and_unknown_clarifies_then_handoffs():
    c = fresh(); cid = engine.create_conversation(c, "clinic", 3)
    r = engine.handle_message(c, cid, "ساعت کاری چیست؟")
    assert "۸ تا ۲۰" in r["reply"]
    cid2 = engine.create_conversation(c, "clinic", 3)
    engine.handle_message(c, cid2, "قیمت بلیط هواپیما به مریخ")
    r = engine.handle_message(c, cid2, "همچنان نامربوط و بی‌پاسخ")
    assert r["action"].startswith("handoff") or r["action"] == "clarify"


def test_cancel_and_reschedule_own_appointment():
    c = fresh(); cid = engine.create_conversation(c, "clinic", 5)
    engine.handle_message(c, cid, "برای مشاوره عمومی نوبت می‌خواهم")
    engine.handle_message(c, cid, "تأیید می‌کنم")
    r = engine.handle_message(c, cid, "نوبتم را جابه‌جا کنید")
    assert r["action"].startswith("appointment_rescheduled")
    r = engine.handle_message(c, cid, "نوبتم را لغو کنید")
    assert r["action"].startswith("appointment_cancelled")


def test_dealership_lead_and_stock():
    c = fresh(); cid = engine.create_conversation(c, "dealership", 6)
    before = c.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
    r = engine.handle_message(c, cid, "بودجه‌ام ۱ میلیارد است، برای بازدید خودرو وقت بگیرید")
    assert r["action"] == "lead_created"
    assert c.execute("SELECT COUNT(*) FROM leads").fetchone()[0] == before + 1
    cid2 = engine.create_conversation(c, "dealership", 6)
    r = engine.handle_message(c, cid2, "قیمت خودروهای موجود چقدر است؟")
    assert "تومان" in r["reply"]


def test_slot_capacity_never_exceeded_under_concurrency():
    c = fresh()
    slot = c.execute("SELECT * FROM availability_slots ORDER BY id LIMIT 1").fetchone()
    c.execute("UPDATE availability_slots SET capacity=1, booked_count=0 WHERE id=?", (slot["id"],)); c.commit()
    results = []
    def book(i):
        conv = {"id": engine.create_conversation(c, "clinic", 10 + i), "customer_id": 10 + i}
        results.append(engine._book(c, conv, {"service_id": 1, "slot_id": slot["id"]}))
    threads = [threading.Thread(target=book, args=(i,)) for i in range(6)]
    [t.start() for t in threads]; [t.join() for t in threads]
    assert sum(1 for r in results if r) == 1
    assert c.execute("SELECT booked_count FROM availability_slots WHERE id=?", (slot["id"],)).fetchone()[0] == 1


def test_audio_mock_and_metrics():
    c = fresh(); cid = engine.create_conversation(c, "clinic", 7)
    r = engine.handle_message(c, cid, "", audio_file_id="sample-1")
    assert r["action"] == "ask_confirmation"
    m = engine.metrics(c)
    assert m["conversations"] >= 1 and "p95_response_ms" in m
