"""Deterministic conversation state machine + mock WhatsApp/CRM adapters.

The LLM (mock here) only classifies intent and phrases knowledge-grounded
answers. Booking state, slot capacity, safety gates and CRM writes are
deterministic code validated against the database.
"""
import json, os, re, sqlite3, threading, time
from datetime import datetime, timedelta
from . import data as seed

DB_PATH = os.environ.get("DEMO_DB", os.path.join(os.path.dirname(__file__), "..", "demo.db"))
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, display_name TEXT, phone_masked TEXT, channel TEXT, segment TEXT, is_synthetic INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY, customer_id INT, scenario TEXT, state TEXT DEFAULT 'idle', context TEXT DEFAULT '{}', assigned_staff TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, conversation_id INT, sender TEXT, modality TEXT DEFAULT 'text', body TEXT, intent TEXT, confidence REAL, created_at TEXT);
CREATE TABLE IF NOT EXISTS knowledge_items(id INTEGER PRIMARY KEY, scenario TEXT, topic TEXT, question TEXT, answer TEXT, source_label TEXT DEFAULT 'synthetic-kb', active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS services(id INTEGER PRIMARY KEY, name_fa TEXT, duration_minutes INT, price_toman INT, preparation_fa TEXT, active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS providers(id INTEGER PRIMARY KEY, display_name TEXT, specialty TEXT, active INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS availability_slots(id INTEGER PRIMARY KEY, provider_id INT, starts_at TEXT, ends_at TEXT, capacity INT, booked_count INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS appointments(id INTEGER PRIMARY KEY, customer_id INT, provider_id INT, service_id INT, slot_id INT, status TEXT DEFAULT 'confirmed', reminder_status TEXT DEFAULT 'scheduled', created_at TEXT);
CREATE TABLE IF NOT EXISTS vehicles(id INTEGER PRIMARY KEY, make TEXT, model TEXT, year INT, trim TEXT, price_toman INT, stock_qty INT);
CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY, customer_id INT, scenario TEXT, interest TEXT, budget_toman INT, preferred_time TEXT, status TEXT DEFAULT 'new', owner TEXT, next_followup_at TEXT);
CREATE TABLE IF NOT EXISTS handoffs(id INTEGER PRIMARY KEY, conversation_id INT, reason TEXT, priority TEXT, summary_fa TEXT, status TEXT DEFAULT 'open', assigned_staff TEXT, created_at TEXT, resolved_at TEXT);
CREATE TABLE IF NOT EXISTS message_outbox(id INTEGER PRIMARY KEY, conversation_id INT, template TEXT, body TEXT, scheduled_at TEXT, status TEXT DEFAULT 'Mock — not sent', sent_at TEXT);
CREATE TABLE IF NOT EXISTS agent_runs(id INTEGER PRIMARY KEY, conversation_id INT, intent TEXT, status TEXT, duration_ms REAL, model TEXT, estimated_cost_usd REAL DEFAULT 0, created_at TEXT);
"""

SENSITIVE = ["درد شدید", "خونریزی", "تنگی نفس", "بیهوش", "تب بالا", "اورژانس",
             "تشخیص بده", "چه دارویی", "تجویز", "علائمم", "سکته"]
HUMAN = ["انسان", "اپراتور", "پشتیبانی انسانی", "با کسی صحبت", "کارمند"]
COMPLAINT = ["شکایت", "ناراضی", "بدرفتاری", "افتضاح", "پولم را پس"]
BOOKING = ["رزرو", "نوبت می‌خواهم", "نوبت میخواهم", "وقت بگیر", "نوبت بگیر", "بازدید"]
CANCEL = ["لغو", "کنسل"]
RESCHEDULE = ["جابه‌جا", "تغییر زمان", "عوض کنم"]
PRICE = ["قیمت", "هزینه", "چقدر", "موجود", "بودجه"]
CONFIRM = ["تأیید می‌کنم", "تایید می‌کنم", "بله", "درست است", "ثبت کن", "تأیید"]
REJECT = ["نه", "نمی‌خواهم", "منصرف"]


def connect(path=None):
    conn = sqlite3.connect(path or DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path=None):
    conn = connect(path)
    conn.executescript(SCHEMA)
    if conn.execute("SELECT COUNT(*) c FROM services").fetchone()["c"] == 0:
        conn.executemany("INSERT INTO services(name_fa,duration_minutes,price_toman,preparation_fa) VALUES(?,?,?,?)", seed.SERVICES)
        conn.executemany("INSERT INTO providers(display_name,specialty) VALUES(?,?)", seed.PROVIDERS)
        conn.executemany("INSERT INTO availability_slots(provider_id,starts_at,ends_at,capacity) VALUES(:provider_id,:starts_at,:ends_at,:capacity)", seed.slots())
        for scenario, items in (("clinic", seed.clinic_knowledge()), ("dealership", seed.dealership_knowledge())):
            conn.executemany("INSERT INTO knowledge_items(scenario,topic,question,answer) VALUES(?,?,?,?)",
                             [(scenario, i["topic"], i["question"], i["answer"]) for i in items])
        conn.executemany("INSERT INTO vehicles(make,model,year,trim,price_toman,stock_qty) VALUES(:make,:model,:year,:trim,:price_toman,:stock_qty)", seed.vehicles())
        for i in range(80):
            conn.execute("INSERT INTO customers(display_name,phone_masked,channel,segment) VALUES(?,?,?,?)",
                         (f"مشتری نمونه {i+1}", f"0912***{1000+i}", "whatsapp-simulator", "synthetic"))
        now = datetime.now().isoformat()
        for i in range(30):
            slot = conn.execute("SELECT * FROM availability_slots WHERE id=?", (i * 7 + 1,)).fetchone()
            conn.execute("UPDATE availability_slots SET booked_count=booked_count+1 WHERE id=?", (slot["id"],))
            conn.execute("INSERT INTO appointments(customer_id,provider_id,service_id,slot_id,status,created_at) VALUES(?,?,?,?,?,?)",
                         (i + 1, slot["provider_id"], i % 8 + 1, slot["id"],
                          ["confirmed", "completed", "cancelled"][i % 3], now))
        for i in range(40):
            conn.execute("INSERT INTO leads(customer_id,scenario,interest,budget_toman,preferred_time,status,owner,next_followup_at) VALUES(?,?,?,?,?,?,?,?)",
                         (i + 1, "dealership", "خودروی نمونه", 1_000_000_000 + i * 10_000_000,
                          "شنبه صبح", ["new", "contacted", "visit_booked"][i % 3], "sales-a",
                          (datetime.now() + timedelta(days=1)).isoformat()))
        conn.commit()
    return conn


def normalize(text):
    return text.replace("ي", "ی").replace("ك", "ک").strip()


def detect_intent(text, scenario="clinic"):
    """Deterministic mock classifier (stand-in for the LLM JSON classifier)."""
    t = normalize(text)
    if any(k in t for k in SENSITIVE):
        return "sensitive", 0.98, "sensitive_medical"
    if any(k in t for k in HUMAN):
        return "human_request", 0.97, None
    if any(k in t for k in COMPLAINT):
        return "complaint", 0.95, None
    if any(k in t for k in ("چگونه", "چطور")) and "؟" in t:
        return "faq", 0.88, None
    if any(k in t for k in CANCEL):
        return "cancel", 0.93, None
    if any(k in t for k in RESCHEDULE):
        return "reschedule", 0.92, None
    if any(k in t for k in BOOKING):
        return "booking", 0.94, None
    if any(k in t for k in PRICE):
        return "price_or_stock", 0.90, None
    if len(t) < 4:
        return "other", 0.40, None
    return "faq", 0.85, None


def search_knowledge(conn, scenario, text):
    words = set(re.findall(r"[\w\u0600-\u06FF]+", normalize(text)))
    best, score = None, 0
    for row in conn.execute("SELECT * FROM knowledge_items WHERE scenario=? AND active=1", (scenario,)):
        hay = set(re.findall(r"[\w\u0600-\u06FF]+", row["topic"] + " " + row["question"]))
        s = len(words & hay) + (2 if row["topic"] in normalize(text) else 0)
        if s > score:
            best, score = row, s
    return best if score >= 2 else None


def _handoff(conn, conv, reason, priority="normal"):
    last = conn.execute("SELECT body FROM messages WHERE conversation_id=? AND sender='customer' ORDER BY id DESC LIMIT 1",
                        (conv["id"],)).fetchone()
    summary = f"دلیل تحویل: {reason}. آخرین پیام مشتری: {(last['body'] if last else '')[:200]}"
    cur = conn.execute("INSERT INTO handoffs(conversation_id,reason,priority,summary_fa,created_at) VALUES(?,?,?,?,?)",
                       (conv["id"], reason, priority, summary, datetime.now().isoformat()))
    conn.execute("UPDATE conversations SET state='handoff' WHERE id=?", (conv["id"],))
    return cur.lastrowid


def _free_slots(conn, limit=3):
    return conn.execute(
        "SELECT s.*, p.display_name FROM availability_slots s JOIN providers p ON p.id=s.provider_id "
        "WHERE s.booked_count < s.capacity AND s.starts_at > ? ORDER BY s.starts_at LIMIT ?",
        (datetime.now().isoformat(), limit)).fetchall()


def _book(conn, conv, ctx):
    """Atomic capacity check: only succeeds if a seat is still free."""
    with _lock:
        cur = conn.execute(
            "UPDATE availability_slots SET booked_count=booked_count+1 WHERE id=? AND booked_count<capacity AND starts_at>?",
            (ctx["slot_id"], datetime.now().isoformat()))
        if cur.rowcount == 0:
            conn.commit()
            return None
        slot = conn.execute("SELECT * FROM availability_slots WHERE id=?", (ctx["slot_id"],)).fetchone()
        cur = conn.execute(
            "INSERT INTO appointments(customer_id,provider_id,service_id,slot_id,created_at) VALUES(?,?,?,?,?)",
            (conv["customer_id"], slot["provider_id"], ctx["service_id"], ctx["slot_id"], datetime.now().isoformat()))
        appt_id = cur.lastrowid
        remind_at = (datetime.fromisoformat(slot["starts_at"]) - timedelta(hours=24)).isoformat()
        conn.execute("INSERT INTO message_outbox(conversation_id,template,body,scheduled_at) VALUES(?,?,?,?)",
                     (conv["id"], "appointment_reminder",
                      f"یادآوری نوبت نمونه شما در {slot['starts_at'][:16]} (Mock — not sent)", remind_at))
        conn.execute("UPDATE conversations SET state='booked' WHERE id=?", (conv["id"],))
        conn.commit()
        return appt_id


def create_conversation(conn, scenario="clinic", customer_id=1):
    now = datetime.now().isoformat()
    cur = conn.execute("INSERT INTO conversations(customer_id,scenario,created_at,updated_at) VALUES(?,?,?,?)",
                       (customer_id, scenario, now, now))
    conn.commit()
    return cur.lastrowid


def handle_message(conn, conv_id, text, audio_file_id=None):
    started = time.perf_counter()
    if audio_file_id:  # mock ASR: fixed transcript for the sample file
        text = "برای چکاپ سالانه نوبت می‌خواهم"
    text = normalize(text or "")
    conv = conn.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()
    if conv is None:
        raise KeyError("conversation not found")
    ctx = json.loads(conv["context"] or "{}")
    intent, confidence, sensitive_reason = detect_intent(text, conv["scenario"])
    conn.execute("INSERT INTO messages(conversation_id,sender,modality,body,intent,confidence,created_at) VALUES(?,?,?,?,?,?,?)",
                 (conv_id, "customer", "audio" if audio_file_id else "text", text, intent, confidence, datetime.now().isoformat()))
    action, reply = "none", ""

    if intent in ("sensitive", "human_request", "complaint"):
        reason = {"sensitive": "sensitive_medical", "human_request": "human_request",
                  "complaint": "complaint"}[intent]
        hid = _handoff(conn, conv, reason, "high" if intent == "sensitive" else "normal")
        action = f"handoff:{hid}"
        reply = ("پیام شما را برای بررسی همکاران انسانی ثبت کردم و به‌زودی پاسخ می‌دهند. "
                 "من تشخیص یا توصیه درمانی نمی‌دهم." if intent == "sensitive"
                 else "درخواست شما ثبت شد؛ همکار انسانی به‌زودی پاسخ می‌دهد.")
    elif conv["state"] == "confirming_booking" and any(k in text for k in CONFIRM) and not any(text == k for k in REJECT):
        appt = _book(conn, conv, ctx)
        if appt:
            action = f"appointment_created:{appt}"
            reply = f"نوبت نمونه شما ثبت شد (کد {appt}). یادآوری در صف ارسال شبیه‌سازی‌شده قرار گرفت."
        else:
            action = "slot_conflict"
            conn.execute("UPDATE conversations SET state='collecting_booking' WHERE id=?", (conv_id,))
            reply = "این زمان تازه پر شد. لطفاً زمان دیگری انتخاب کنید."
    elif conv["state"] == "confirming_booking" and any(k in text for k in REJECT):
        conn.execute("UPDATE conversations SET state='idle', context='{}' WHERE id=?", (conv_id,))
        action, reply = "booking_abandoned", "رزرو لغو شد؛ هر وقت خواستید دوباره پیام بدهید."
    elif intent == "booking" or conv["state"] == "collecting_booking":
        if conv["scenario"] == "dealership":
            budget = _extract_budget(text)
            conn.execute("INSERT INTO leads(customer_id,scenario,interest,budget_toman,preferred_time,status,owner,next_followup_at) VALUES(?,?,?,?,?,?,?,?)",
                         (conv["customer_id"], "dealership", text[:120], budget, "نامشخص",
                          "visit_booked", "sales-a", (datetime.now() + timedelta(days=1)).isoformat()))
            conn.execute("INSERT INTO message_outbox(conversation_id,template,body,scheduled_at) VALUES(?,?,?,?)",
                         (conv_id, "lead_followup", "پیگیری بازدید نمایشگاه نمونه (Mock — not sent)",
                          (datetime.now() + timedelta(hours=4)).isoformat()))
            action, reply = "lead_created", "درخواست بازدید و مشخصات شما در CRM نمونه ثبت شد و پیگیری زمان‌بندی شد."
        else:
            service = _match_service(conn, text) or (
                conn.execute("SELECT * FROM services WHERE id=?", (ctx["service_id"],)).fetchone()
                if ctx.get("service_id") else None)
            if service is None:
                names = "، ".join(r["name_fa"] for r in conn.execute("SELECT name_fa FROM services"))
                conn.execute("UPDATE conversations SET state='collecting_booking' WHERE id=?", (conv_id,))
                action, reply = "ask_service", f"برای کدام خدمت نوبت می‌خواهید؟ {names}"
            else:
                slots = _free_slots(conn)
                slot = _pick_slot(text, slots) or (slots[0] if slots else None)
                if slot is None:
                    hid = _handoff(conn, conv, "no_slots")
                    action, reply = f"handoff:{hid}", "زمان خالی پیدا نشد؛ درخواست شما به پذیرش تحویل داده شد."
                else:
                    ctx = {"service_id": service["id"], "slot_id": slot["id"]}
                    conn.execute("UPDATE conversations SET state='confirming_booking', context=? WHERE id=?",
                                 (json.dumps(ctx), conv_id))
                    action = "ask_confirmation"
                    reply = (f"{service['name_fa']} با {slot['display_name']} در {slot['starts_at'][:16]} "
                             f"({service['price_toman']:,} تومان نمونه). تأیید می‌کنید؟")
    elif intent in ("cancel", "reschedule"):
        appt = conn.execute("SELECT * FROM appointments WHERE customer_id=? AND status='confirmed' ORDER BY id DESC LIMIT 1",
                            (conv["customer_id"],)).fetchone()
        if appt is None:
            action, reply = "no_appointment", "نوبت فعالی برای شما پیدا نشد."
        elif intent == "cancel":
            with _lock:
                conn.execute("UPDATE appointments SET status='cancelled' WHERE id=?", (appt["id"],))
                conn.execute("UPDATE availability_slots SET booked_count=MAX(booked_count-1,0) WHERE id=?", (appt["slot_id"],))
            action, reply = f"appointment_cancelled:{appt['id']}", f"نوبت {appt['id']} لغو شد."
        else:
            slots = _free_slots(conn)
            if slots:
                with _lock:
                    conn.execute("UPDATE availability_slots SET booked_count=MAX(booked_count-1,0) WHERE id=?", (appt["slot_id"],))
                    conn.execute("UPDATE availability_slots SET booked_count=booked_count+1 WHERE id=? AND booked_count<capacity", (slots[0]["id"],))
                    conn.execute("UPDATE appointments SET slot_id=?, provider_id=? WHERE id=?",
                                 (slots[0]["id"], slots[0]["provider_id"], appt["id"]))
                action = f"appointment_rescheduled:{appt['id']}"
                reply = f"نوبت شما به {slots[0]['starts_at'][:16]} جابه‌جا شد."
            else:
                action, reply = "no_slots", "زمان جایگزین خالی پیدا نشد."
    elif intent == "price_or_stock" and conv["scenario"] == "dealership":
        budget = _extract_budget(text)
        rows = conn.execute("SELECT * FROM vehicles WHERE stock_qty>0 ORDER BY price_toman LIMIT 3").fetchall()
        action = "vehicle_list"
        reply = "خودروهای موجود نمونه: " + "؛ ".join(
            f"{r['make']} {r['model']} {r['year']} — {r['price_toman']:,} تومان (موجودی {r['stock_qty']})" for r in rows)
        if budget:
            conn.execute("INSERT INTO leads(customer_id,scenario,interest,budget_toman,status,owner,next_followup_at) VALUES(?,?,?,?,?,?,?)",
                         (conv["customer_id"], "dealership", text[:120], budget, "new", "sales-a",
                          (datetime.now() + timedelta(days=1)).isoformat()))
            action = "lead_created"
    else:
        item = search_knowledge(conn, conv["scenario"], text)
        if item is not None and confidence >= 0.70:
            action = f"faq:{item['id']}"
            reply = item["answer"]
        else:
            ctx["clarifications"] = ctx.get("clarifications", 0) + 1
            if ctx["clarifications"] > 1 or confidence < 0.70:
                hid = _handoff(conn, conv, "low_confidence")
                action, reply = f"handoff:{hid}", "مطمئن نیستم؛ سؤال شما را به همکار انسانی تحویل دادم."
            else:
                conn.execute("UPDATE conversations SET context=? WHERE id=?", (json.dumps(ctx), conv_id))
                action, reply = "clarify", "می‌توانید کمی دقیق‌تر بگویید چه اطلاعاتی می‌خواهید؟"

    conn.execute("INSERT INTO messages(conversation_id,sender,body,intent,confidence,created_at) VALUES(?,?,?,?,?,?)",
                 (conv_id, "agent", reply, intent, confidence, datetime.now().isoformat()))
    duration = (time.perf_counter() - started) * 1000
    conn.execute("INSERT INTO agent_runs(conversation_id,intent,status,duration_ms,model,created_at) VALUES(?,?,?,?,?,?)",
                 (conv_id, intent, "ok", duration, "mock-deterministic", datetime.now().isoformat()))
    conn.execute("UPDATE conversations SET updated_at=? WHERE id=?", (datetime.now().isoformat(), conv_id))
    conn.commit()
    state = conn.execute("SELECT state FROM conversations WHERE id=?", (conv_id,)).fetchone()["state"]
    return {"reply": reply, "intent": intent, "confidence": confidence,
            "action": action, "state": state, "duration_ms": round(duration, 2)}


def _match_service(conn, text):
    for row in conn.execute("SELECT * FROM services WHERE active=1"):
        if row["name_fa"] in text or row["name_fa"].split()[0] in text and len(row["name_fa"].split()[0]) > 3:
            return row
    return None


def _pick_slot(text, slots):
    m = re.search(r"(\d{1,2})[:٫](\d{2})", text)
    if m:
        hh = f"{int(m.group(1)):02d}:{m.group(2)}"
        for s in slots:
            if s["starts_at"][11:16] == hh:
                return s
    return None


def _extract_budget(text):
    m = re.search(r"(\d[\d,٬]*)\s*(میلیارد|میلیون)", text)
    if not m:
        return None
    value = int(m.group(1).replace(",", "").replace("٬", ""))
    return value * (1_000_000_000 if m.group(2) == "میلیارد" else 1_000_000)


def metrics(conn):
    def one(sql):
        return conn.execute(sql).fetchone()[0]
    runs = [r[0] for r in conn.execute("SELECT duration_ms FROM agent_runs ORDER BY duration_ms")]
    p95 = runs[int(len(runs) * 0.95) - 1] if runs else 0
    booked = one("SELECT COUNT(*) FROM appointments WHERE status='confirmed'")
    return {"appointments_confirmed": booked,
            "handoffs_open": one("SELECT COUNT(*) FROM handoffs WHERE status='open'"),
            "leads": one("SELECT COUNT(*) FROM leads"),
            "outbox_pending": one("SELECT COUNT(*) FROM message_outbox"),
            "conversations": one("SELECT COUNT(*) FROM conversations"),
            "p95_response_ms": round(p95, 2),
            "reminders_scheduled": one("SELECT COUNT(*) FROM message_outbox WHERE template='appointment_reminder'")}
