import os
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from . import engine

app = FastAPI(title="WhatsApp Clinic/Dealership Agent (simulator)")
conn = engine.init_db()


@app.exception_handler(HTTPException)
async def error_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code,
                        content={"error": {"code": "error", "message": str(exc.detail), "details": {}}})


class NewConversation(BaseModel):
    scenario: str = "clinic"
    customer_ref: int = 1


class NewMessage(BaseModel):
    text: str | None = None
    audio_file_id: str | None = None


@app.get("/")
def index():
    return FileResponse(os.path.join(os.path.dirname(__file__), "static.html"))


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/readyz")
def readyz():
    return {"ok": True, "simulator": True, "synthetic": True}


@app.post("/api/conversations")
def create(body: NewConversation):
    if body.scenario not in ("clinic", "dealership"):
        raise HTTPException(422, "scenario must be clinic or dealership")
    cid = engine.create_conversation(conn, body.scenario, body.customer_ref)
    return {"id": cid, "scenario": body.scenario, "state": "idle"}


@app.post("/api/conversations/{conv_id}/messages")
def message(conv_id: int, body: NewMessage):
    try:
        return engine.handle_message(conn, conv_id, body.text or "", body.audio_file_id)
    except KeyError:
        raise HTTPException(404, "conversation not found")


@app.get("/api/conversations/{conv_id}")
def get_conversation(conv_id: int):
    conv = conn.execute("SELECT * FROM conversations WHERE id=?", (conv_id,)).fetchone()
    if conv is None:
        raise HTTPException(404, "conversation not found")
    msgs = [dict(r) for r in conn.execute(
        "SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (conv_id,))]
    return {**dict(conv), "messages": msgs}


@app.get("/api/conversations")
def list_conversations(state: str | None = None, scenario: str | None = None):
    q, args = "SELECT * FROM conversations WHERE 1=1", []
    if state:
        q += " AND state=?"; args.append(state)
    if scenario:
        q += " AND scenario=?"; args.append(scenario)
    return [dict(r) for r in conn.execute(q + " ORDER BY id DESC LIMIT 100", args)]


@app.get("/api/calendar/slots")
def slots(date: str | None = None):
    q = ("SELECT s.*, p.display_name FROM availability_slots s JOIN providers p ON p.id=s.provider_id "
         "WHERE s.booked_count<s.capacity")
    args = []
    if date:
        q += " AND s.starts_at LIKE ?"; args.append(date + "%")
    return [dict(r) for r in conn.execute(q + " ORDER BY s.starts_at LIMIT 50", args)]


@app.post("/api/appointments/{appt_id}/cancel")
def cancel(appt_id: int):
    appt = conn.execute("SELECT * FROM appointments WHERE id=?", (appt_id,)).fetchone()
    if appt is None:
        raise HTTPException(404, "appointment not found")
    conn.execute("UPDATE appointments SET status='cancelled' WHERE id=?", (appt_id,))
    conn.execute("UPDATE availability_slots SET booked_count=MAX(booked_count-1,0) WHERE id=?", (appt["slot_id"],))
    conn.commit()
    return {"id": appt_id, "status": "cancelled"}


@app.get("/api/appointments")
def appointments():
    return [dict(r) for r in conn.execute(
        "SELECT a.*, s.name_fa, sl.starts_at FROM appointments a JOIN services s ON s.id=a.service_id "
        "JOIN availability_slots sl ON sl.id=a.slot_id ORDER BY a.id DESC LIMIT 100")]


@app.get("/api/handoffs")
def handoffs(status: str = "open"):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM handoffs WHERE status=? ORDER BY id DESC", (status,))]


@app.post("/api/handoffs/{hid}/assign")
def assign(hid: int):
    conn.execute("UPDATE handoffs SET assigned_staff='staff-a', status='assigned' WHERE id=?", (hid,))
    conn.commit()
    return {"id": hid, "status": "assigned"}


@app.post("/api/handoffs/{hid}/resolve")
def resolve(hid: int):
    from datetime import datetime
    conn.execute("UPDATE handoffs SET status='resolved', resolved_at=? WHERE id=?",
                 (datetime.now().isoformat(), hid))
    conn.commit()
    return {"id": hid, "status": "resolved"}


@app.get("/api/leads")
def leads(status: str | None = None):
    if status:
        return [dict(r) for r in conn.execute("SELECT * FROM leads WHERE status=? ORDER BY id DESC", (status,))]
    return [dict(r) for r in conn.execute("SELECT * FROM leads ORDER BY id DESC LIMIT 100")]


@app.get("/api/outbox")
def outbox():
    return [dict(r) for r in conn.execute("SELECT * FROM message_outbox ORDER BY id DESC LIMIT 100")]


@app.post("/api/reminders/run-due")
def run_due():
    from datetime import datetime
    cur = conn.execute("UPDATE message_outbox SET status='Mock — not sent (due, simulated)', sent_at=? "
                       "WHERE scheduled_at<=? AND sent_at IS NULL",
                       (datetime.now().isoformat(), datetime.now().isoformat()))
    conn.commit()
    return {"processed": cur.rowcount, "note": "Mock — no real message was sent"}


@app.get("/api/metrics/summary")
def summary():
    return engine.metrics(conn)
