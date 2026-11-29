"""Headless Gemini Live check: sends text turns, prints tool calls + replies, verifies the DB changed.

Usage (needs GEMINI_API_KEY in .env):  python scripts/live_smoke_test.py
"""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("YAARI_DB", os.path.join(tempfile.gettempdir(), "yaari_smoke.db"))
if os.path.exists(os.environ["YAARI_DB"]):
    os.remove(os.environ["YAARI_DB"])

from dotenv import load_dotenv  # noqa: E402

load_dotenv()
from app import services as S  # noqa: E402
from app.agent import GeminiLive  # noqa: E402
from app.db import init_db  # noqa: E402

TURNS = ["Aaj ka plan batao", "Sharma ji ne 450 ka saamaan udhaar liya", "Gupta ji ka paanch hazaar udhaar likho", "haan pakka",
         "galat ho gaya, last wala hatao", "Rice 5 bags khatam, supplier ko order bhejo", "Kiska kitna baaki hai?"]


async def main():
    init_db()
    sid = S.shop_for_token(S.demo_login("kirana"))["id"]
    agent = GeminiLive(os.environ["GEMINI_API_KEY"], os.getenv("GEMINI_MODEL", "gemini-3.8-live"), sid)
    audio_q, text_q = asyncio.Queue(), asyncio.Queue()
    turns, buf, audio, spoke = list(TURNS), [], [0], [False]

    async def on_audio(b):
        audio[0] += len(b)
        spoke[0] = True

    await text_q.put(turns.pop(0))

    async def run():
        async for ev in agent.start_session(audio_q, text_q, on_audio):
            if ev["type"] == "yaari":
                buf.append(ev["text"])
            elif ev["type"] == "tool_call":
                print(f"   TOOL {ev['name']}({ev['args']}) -> {ev['result'].get('say')}")
            elif ev["type"] == "turn_complete":
                if not spoke[0] and not buf:
                    continue  # tool-call turn ended; wait for Yaari's spoken reply
                print("YAARI:", "".join(buf).strip()); buf.clear(); spoke[0] = False
                if not turns:
                    return
                t = turns.pop(0); print("\nOWNER:", t); await text_q.put(t)
            elif ev["type"] == "error":
                print("ERROR:", ev["error"]); return

    try:
        await asyncio.wait_for(run(), 150)
    except asyncio.TimeoutError:
        print("timed out")
    print(f"\naudio received: {audio[0]} bytes")
    print("dues now:", [(d["name"], d["balance"]) for d in S.dues_list(sid)])


if __name__ == "__main__":
    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("Set GEMINI_API_KEY in .env first")
    asyncio.run(main())
