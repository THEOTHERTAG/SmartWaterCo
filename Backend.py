"""
DripHub Backend.py — optional WhatsApp alerts for the water leak monitor.

Run:
  pip install fastapi uvicorn httpx python-dotenv
  # create .env with TWILIO_* keys (see below)
  python Backend.py

Listens on http://0.0.0.0:8000 by default.
The front-end calls:
  GET  /health
  POST /api/test-whatsapp
  POST /api/telemetry
  POST /api/alert-now

.env example:
  BACKEND_API_KEY=optional-secret
  TWILIO_ACCOUNT_SID=ACxxxxxxxx
  TWILIO_AUTH_TOKEN=xxxxxxxx
  TWILIO_WHATSAPP_FROM=whatsapp:+14155238886
  TWILIO_WHATSAPP_TO=whatsapp:+91xxxxxxxxxx
"""

from __future__ import annotations

import os
import time
from typing import Any, Optional

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore

API_KEY = os.getenv("BACKEND_API_KEY", "").strip()
TWILIO_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_FROM = os.getenv("TWILIO_WHATSAPP_FROM", "").strip()
TWILIO_TO = os.getenv("TWILIO_WHATSAPP_TO", "").strip()

app = FastAPI(title="DripHub Backend", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_last_alert_at = 0.0
_last_state: dict[str, Any] = {}


def twilio_ready() -> bool:
    return bool(TWILIO_SID and TWILIO_TOKEN and TWILIO_FROM and TWILIO_TO and httpx)


def check_key(x_api_key: Optional[str]) -> None:
    if not API_KEY:
        return
    if (x_api_key or "") != API_KEY:
        raise HTTPException(status_code=401, detail="wrong API key")


class Telemetry(BaseModel):
    flow: float = 0
    leak: bool = False
    state: str = ""
    limit: float = 0
    pump: bool = True
    valve: bool = True
    mode: str = ""
    ts: Optional[float] = None


def send_whatsapp(body: str) -> dict[str, Any]:
    if not twilio_ready():
        return {"sent": False, "reason": "Twilio keys are missing in the backend"}
    url = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_SID}/Messages.json"
    data = {"From": TWILIO_FROM, "To": TWILIO_TO, "Body": body}
    with httpx.Client(timeout=20.0) as client:
        r = client.post(url, data=data, auth=(TWILIO_SID, TWILIO_TOKEN))
    if r.status_code >= 400:
        return {"sent": False, "reason": f"Twilio error {r.status_code}: {r.text[:200]}"}
    return {"sent": True, "sid": r.json().get("sid")}


@app.get("/health")
def health():
    return {
        "ok": True,
        "service": "DripHub Backend",
        "twilio_configured": twilio_ready(),
        "api_key_required": bool(API_KEY),
        "ts": time.time(),
    }


@app.post("/api/test-whatsapp")
def test_whatsapp(x_api_key: Optional[str] = Header(default=None)):
    check_key(x_api_key)
    if not twilio_ready():
        return {"ok": True, "sent": False, "reason": "Twilio keys are missing in the backend"}
    result = send_whatsapp("DripHub test: WhatsApp alerts are working.")
    return {"ok": True, **result}


@app.post("/api/alert-now")
async def alert_now(request: Request, x_api_key: Optional[str] = Header(default=None)):
    check_key(x_api_key)
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    leak = bool(payload.get("leak"))
    flow = payload.get("flow", "?")
    if leak:
        body = f"DripHub ALERT: leak detected (flow ≈ {flow}). Pump stopped."
    else:
        body = f"DripHub: leak cleared / reset (flow ≈ {flow})."
    result = send_whatsapp(body)
    return {"ok": True, **result}


@app.post("/api/telemetry")
async def telemetry(request: Request, x_api_key: Optional[str] = Header(default=None)):
    global _last_alert_at, _last_state
    check_key(x_api_key)
    try:
        data = await request.json()
    except Exception:
        data = {}
    leak = bool(data.get("leak"))
    prev_leak = bool(_last_state.get("leak"))
    _last_state = data
    now = time.time()
    alerted = False
    reason = ""

    # Alert on rising edge of leak, with a short cooldown
    if leak and not prev_leak and (now - _last_alert_at) > 8:
        result = send_whatsapp(
            f"DripHub ALERT: leak detected (flow ≈ {data.get('flow', '?')}). Pump stopped."
        )
        alerted = result.get("sent", False)
        reason = result.get("reason", "")
        if alerted:
            _last_alert_at = now
    elif not leak and prev_leak and (now - _last_alert_at) > 3:
        result = send_whatsapp("DripHub: leak cleared. System reset.")
        alerted = result.get("sent", False)
        reason = result.get("reason", "")
        if alerted:
            _last_alert_at = now

    return {
        "ok": True,
        "alerted": alerted,
        "reason": reason,
        "twilio_configured": twilio_ready(),
    }


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    print(f"DripHub Backend on http://{host}:{port}  ·  Twilio={'yes' if twilio_ready() else 'no'}")
    uvicorn.run(app, host=host, port=port)
