"""Yaari server: REST for the dashboard + offline voice, WebSocket for Gemini Live voice."""
import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import engine, services as S
from .db import init_db
from .textutil import romanize

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("yaari")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-live")
GEMINI_VOICE = os.getenv("GEMINI_VOICE", "Aoede")
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


def gemini_ready():
    return bool(GEMINI_API_KEY) and not GEMINI_API_KEY.startswith("your-")


async def automation_loop():
    while True:
        try:
            n = await asyncio.to_thread(S.run_automations)
            if n:
                log.info("automations queued %s follow-ups", n)
        except Exception:
            log.exception("automation loop error")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app):
    init_db()
    task = asyncio.create_task(automation_loop())
    log.info("Yaari ready. Gemini Live: %s", "ON" if gemini_ready() else "OFF (offline voice mode)")
    yield
    task.cancel()


app = FastAPI(title="Yaari", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


@app.middleware("http")
async def revalidate_frontend(request, call_next):
    """Browsers must re-check the page, JS and CSS on every load (cheap 304 if unchanged),
    so nobody ever runs a stale copy of the frontend after an update."""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def current_shop(authorization: str = Header(default="")):
    shop = S.shop_for_token(authorization.removeprefix("Bearer ").strip())
    if not shop:
        raise HTTPException(401, "Login required")
    return shop


class LoginIn(BaseModel):
    phone: str
    pin: str


class RegisterIn(BaseModel):
    name: str
    type: str
    owner_name: str
    phone: str
    pin: str
    lang: str = "hi"


class CommandIn(BaseModel):
    text: str


class LanguageIn(BaseModel):
    lang: str


@app.get("/")
def index():
    return FileResponse(FRONTEND / "index.html")


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def config():
    return {"gemini": gemini_ready(), "model": GEMINI_MODEL if gemini_ready() else None,
            "message": None if gemini_ready() else "GEMINI_API_KEY not set: running offline voice mode (browser speech + Yaari rule engine)"}


@app.get("/api/shops/wall")
def shops_wall():
    """Shops already on Yaari, for the register card on the home page (no login, no personal details)."""
    return S.shop_wall()


@app.post("/api/login")
def login(body: LoginIn):
    token = S.login(body.phone, body.pin)
    if not token:
        raise HTTPException(401, "Galat phone ya PIN")
    return {"token": token}


@app.post("/api/demo-login/{shop_type}")
def demo_login(shop_type: str):
    token = S.demo_login(shop_type)
    if not token:
        raise HTTPException(404, "Unknown demo shop")
    engine.PENDING.pop(S.shop_for_token(token)["id"], None)   # fresh demo: no half-finished question
    return {"token": token}


@app.post("/api/register")
def register(body: RegisterIn):
    token, err = S.register(body.name, body.type, body.owner_name, body.phone, body.pin, body.lang)
    if err:
        raise HTTPException(400, err)
    return {"token": token}


@app.post("/api/language")
def language(body: LanguageIn, shop=Depends(current_shop)):
    """Switch the shop's voice language (hi | te). Replies, briefing and WhatsApp drafts follow it."""
    try:
        res = S.set_language(shop["id"], body.lang)
    except ValueError as e:
        raise HTTPException(400, str(e))
    engine.PENDING.pop(shop["id"], None)
    return res


@app.get("/api/dashboard")
def dashboard(shop=Depends(current_shop)):
    snap = S.snapshot(shop["id"])
    snap["shop"] = S.public_shop(snap["shop"])
    return snap


@app.post("/api/command")
def command(body: CommandIn, shop=Depends(current_shop)):
    """Offline fallback brain, used when Gemini Live is not configured."""
    res = engine.handle(shop["id"], body.text)
    heard = romanize(body.text)
    if heard != body.text:
        res["heard"] = heard            # Telugu / Devanagari script from speech recognition, shown as Tenglish / Hinglish
    log.info("command %r -> %s", body.text, res.get("intent"))
    return res


@app.post("/api/actions/{action_id}/done")
def action_done(action_id: int, shop=Depends(current_shop)):
    S.set_action_status(shop["id"], action_id, "done")
    return {"ok": True}


@app.post("/api/suggestion/accept")
def accept_suggestion(shop=Depends(current_shop)):
    """One-tap 'Haan, karo' on the briefing suggestion."""
    sug = S.briefing(shop["id"]).get("suggestion")
    if not sug:
        return {"ok": False, "say": "Abhi koi sujhav nahi hai."}
    engine.PENDING.pop(shop["id"], None)
    if sug["action"] == "send_reminder":
        return S.send_reminder(shop["id"], customer=sug["customer"])
    return S.send_message(shop["id"], customer=sug["customer"], message=sug["message"])


@app.post("/api/reset-demo")
def reset_demo(shop=Depends(current_shop)):
    engine.PENDING.pop(shop["id"], None)
    return S.reset_demo(shop["id"])


@app.websocket("/ws")
async def live(ws: WebSocket):
    await ws.accept()
    shop = S.shop_for_token(ws.query_params.get("token", ""))
    if not shop:
        await ws.send_json({"type": "error", "error": "Login required"})
        await ws.close()
        return
    if not gemini_ready():
        await ws.send_json({"type": "error", "error": "GEMINI_API_KEY not set"})
        await ws.close()
        return

    from .agent import GeminiLive
    audio_q, text_q = asyncio.Queue(), asyncio.Queue()

    async def from_client():
        try:
            while True:
                msg = await ws.receive()
                if msg.get("type") == "websocket.disconnect":
                    break
                if msg.get("bytes"):
                    await audio_q.put(msg["bytes"])
                elif msg.get("text"):
                    try:
                        payload = json.loads(msg["text"])
                        await text_q.put(payload.get("text", ""))
                    except json.JSONDecodeError:
                        await text_q.put(msg["text"])
        except WebSocketDisconnect:
            pass

    reader = asyncio.create_task(from_client())
    try:
        agent = GeminiLive(GEMINI_API_KEY, GEMINI_MODEL, shop["id"], voice=GEMINI_VOICE)
        async for ev in agent.start_session(audio_q, text_q, on_audio=ws.send_bytes):
            await ws.send_json(json.loads(S.dumps(ev)))
            if reader.done():
                break
    except Exception as e:
        log.exception("live session failed")
        try:
            await ws.send_json({"type": "error", "error": f"{type(e).__name__}: {e}"})
        except Exception:
            pass
    finally:
        reader.cancel()
        try:
            await ws.close()
        except Exception:
            pass
