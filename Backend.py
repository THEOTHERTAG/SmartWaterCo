"""
DripHub Backend.py: optional WhatsApp alerts for the water leak monitor.

Run:
  pip install fastapi uvicorn httpx python-dotenv
  python Backend.py            # reads .env, see .env.example

Listens on http://127.0.0.1:8000 (this computer only).
To reach it from a phone, set HOST=0.0.0.0 and BACKEND_API_KEY in .env.
"""

from __future__ import annotations

import hmac
import os
import threading
import time
from typing import Any, Optional

from fastapi import Body, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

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
# "null" is what a page opened from a file sends as its origin
ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "null,https://theothertag.github.io").split(",") if o.strip()]

MIN_GAP = 8        # seconds between automatic messages
RETRY_AFTER = 30   # seconds before a failed message is tried again
MAX_PER_HOUR = 30  # protects the Twilio balance

app = FastAPI(title="DripHub Backend", version="1.1")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)

_lock = threading.Lock()
_sent_times: list[float] = []
_leak_reported = False   # True once a leak alert has really been delivered
_retry_at = 0.0
_last_error = ""


def twilio_ready() -> bool:
    return bool(TWILIO_SID and TWILIO_TOKEN and TWILIO_FROM and TWILIO_TO and httpx)


def check_key(x_api_key: Optional[str]) -> None:
    if API_KEY and not hmac.compare_digest((x_api_key or "").encode(), API_KEY.encode()):
        raise HTTPException(status_code=401, detail="wrong API key")


def send_whatsapp(body: str) -> dict[str, Any]:
    if not twilio_ready():
        return {"sent": False, "reason": "Twilio keys are missing in the backend"}
    now = time.time()
    _sent_times[:] = [t for t in _sent_times if now - t < 3600]
    if len(_sent_times) >= MAX_PER_HOUR:
        return {"sent": False, "reason": "hourly message limit reached"}
    _sent_times.append(now)
    url = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_SID}/Messages.json"
    data = {"From": TWILIO_FROM, "To": TWILIO_TO, "Body": body}
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.post(url, data=data, auth=(TWILIO_SID, TWILIO_TOKEN))
    except httpx.HTTPError:
        return {"sent": False, "reason": "could not reach Twilio"}
    if r.status_code >= 400:
        return {"sent": False, "reason": f"Twilio error {r.status_code}"}
    return {"sent": True, "sid": r.json().get("sid")}


def message_for(data: dict[str, Any]) -> str:
    flow = data.get("flow_rate", data.get("flow", "?"))
    if data.get("leak"):
        pump = "Pump stopped." if not data.get("pump") else "Check the pump."
        return f"DripHub ALERT: leak detected (flow {flow} L/min). {pump}"
    return f"DripHub: leak cleared (flow {flow} L/min)."


def reply(result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("sent") and result.get("reason") != "Twilio keys are missing in the backend":
        raise HTTPException(status_code=502, detail=result.get("reason", "not sent"))
    return {"ok": True, **result}


@app.get("/health")
def health():
    return {"ok": True, "service": "DripHub Backend", "twilio_configured": twilio_ready(),
            "api_key_required": bool(API_KEY), "ts": time.time()}


@app.post("/api/test-whatsapp")
def test_whatsapp(x_api_key: Optional[str] = Header(default=None)):
    check_key(x_api_key)
    with _lock:
        return reply(send_whatsapp("DripHub test: WhatsApp alerts are working."))


@app.post("/api/alert-now")
def alert_now(payload: dict = Body(default={}), x_api_key: Optional[str] = Header(default=None)):
    global _leak_reported
    check_key(x_api_key)
    with _lock:
        result = send_whatsapp(message_for(payload))
        if result["sent"]:
            _leak_reported = bool(payload.get("leak"))
        return reply(result)


@app.post("/api/telemetry")
def telemetry(data: dict = Body(default={}), x_api_key: Optional[str] = Header(default=None)):
    """Sends one message when a leak starts and one when it clears, retrying until delivered."""
    global _leak_reported, _retry_at, _last_error
    check_key(x_api_key)
    leak = bool(data.get("leak"))
    alert = None
    with _lock:
        if leak != _leak_reported:
            now = time.time()
            recent = bool(_sent_times) and now - _sent_times[-1] < MIN_GAP
            if now < _retry_at:
                alert = {"sent": False, "error": _last_error}
            elif recent:
                alert = None  # too soon; the next heartbeat sends it
            else:
                result = send_whatsapp(message_for(data))
                if result["sent"]:
                    _leak_reported = leak
                    alert = {"sent": True}
                else:
                    _retry_at = now + RETRY_AFTER
                    _last_error = result["reason"]
                    alert = {"sent": False, "error": _last_error}
    return {"ok": True, "alert": alert, "twilio_configured": twilio_ready()}


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    if host not in ("127.0.0.1", "localhost", "::1") and not API_KEY:
        raise SystemExit("Set BACKEND_API_KEY before listening on the network.")
    print(f"DripHub Backend on http://{host}:{port}  ·  Twilio={'yes' if twilio_ready() else 'no'}")
    uvicorn.run(app, host=host, port=port)
