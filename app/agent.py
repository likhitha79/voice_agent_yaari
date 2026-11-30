"""Gemini Live voice agent: speech in, speech out, tool calls into Yaari services."""
import asyncio
import inspect
import logging
import traceback
from functools import partial

from . import services as S
from .i18n import t as T
from .textutil import fmt_inr, now, romanize_piece

logger = logging.getLogger("yaari.agent")

STR, NUM, BOOL = "STRING", "NUMBER", "BOOLEAN"


def _fn(name, desc, props, required):
    return {"name": name, "description": desc,
            "parameters": {"type": "OBJECT", "properties": {k: {"type": t, "description": d} for k, (t, d) in props.items()},
                           "required": required}}


TOOL_DECLS = [{"function_declarations": [
    _fn("add_udhar", "Record goods/money given on credit (udhaar) to a customer. Amounts above 2000 return needs=confirmation: "
        "ask the owner, and call again with confirmed=true only after a clear yes.",
        {"customer": (STR, "Customer name as spoken, e.g. 'Sharma ji'"), "amount": (NUM, "Rupees"),
         "note": (STR, "What was taken, optional"), "confirmed": (BOOL, "true only after owner confirmed a large amount")},
        ["customer", "amount"]),
    _fn("record_payment", "Record money received from a customer against their khata.",
        {"customer": (STR, "Customer name"), "amount": (NUM, "Rupees received"), "note": (STR, "optional")}, ["customer", "amount"]),
    _fn("add_opening_balance", "Onboarding: carry over an old due from the owner's paper notebook (purana hisaab). Call once per customer.",
        {"customer": (STR, "Customer name"), "amount": (NUM, "Old due in rupees")}, ["customer", "amount"]),
    _fn("get_balance", "How much one customer owes.", {"customer": (STR, "Customer name")}, ["customer"]),
    _fn("get_dues", "List of everyone who owes money, highest first.", {}, []),
    _fn("send_reminder", "Prepare WhatsApp payment reminders. customer='all' for everyone with dues.",
        {"customer": (STR, "Customer name or 'all'")}, ["customer"]),
    _fn("create_job", "Record a work promise with a deadline: repair job, order to arrange, home delivery. "
        "Use for 'bike kal shaam tak ready', 'oil ka dabba mangwa dunga', 'ration 7 baje pahucha dunga'.",
        {"customer": (STR, "Customer name"), "title": (STR, "Short description in owner's words"),
         "due": (STR, "Deadline as ISO 8601 datetime in IST (+05:30). Empty if not said."),
         "amount": (NUM, "Estimated bill, 0 if not said"), "advance": (NUM, "Advance received, 0 if none"),
         "kind": (STR, "job | delivery"), "item": (STR, "Vehicle/appliance/item, e.g. Splendor, AC"),
         "confirmed": (BOOL, "true only after the owner chose to keep an overloaded day (see overpromise alarm)")},
        ["customer", "title"]),
    _fn("book_visit", "Book a home/site visit (AC service, electrician, repair at customer's place).",
        {"customer": (STR, "Customer name"), "title": (STR, "What work"), "when": (STR, "ISO 8601 datetime IST"),
         "amount": (NUM, "Estimate, 0 if unknown"),
         "confirmed": (BOOL, "true only after the owner chose to keep an overloaded day")}, ["customer", "title", "when"]),
    _fn("get_bharosa", "Bharosa (trust) score: how many promises in the last 30 days were kept on time.", {}, []),
    _fn("update_job", "Change status of a customer's open job. 'ready' automatically prepares a WhatsApp message to the customer.",
        {"customer": (STR, "Customer name"), "status": (STR, "ready | done | cancelled"), "item": (STR, "optional item to pick the right job")},
        ["customer", "status"]),
    _fn("order_supplier", "Prepare a restock order for the right supplier. Call it IMMEDIATELY with the items exactly as the "
        "owner said them: Yaari picks the supplier from what each one sells, and no quantity means the usual quantity. "
        "Do not ask which supplier or how much.",
        {"items": (STR, "Items as said, with quantity only if the owner gave one, e.g. 'rice bags' or 'atta 10 kilo'"),
         "supplier": (STR, "Supplier name, only if the owner named one")}, ["items"]),
    _fn("send_message", "Prepare a custom WhatsApp message to a customer (offers, service-due, updates).",
        {"customer": (STR, "Customer name"), "message": (STR, "Message text in the owner's language (Hinglish or Telugu)")}, ["customer", "message"]),
    _fn("undo_last", "Undo the most recent entry when the owner says it was wrong (galat, hatao, undo).", {}, []),
    _fn("get_briefing", "Today's plan: promises due, late jobs, ready pickups, dues and one suggestion.", {}, []),
]}]


def tool_mapping(shop_id):
    m = {n: partial(getattr(S, n), shop_id) for n in
         ("add_udhar", "record_payment", "add_opening_balance", "get_balance", "get_dues", "send_reminder", "create_job",
          "book_visit", "update_job", "order_supplier", "send_message", "undo_last")}
    m["get_bharosa"] = partial(S.bharosa_say, shop_id)
    m["get_briefing"] = lambda: {k: v for k, v in S.briefing(shop_id).items() if k in ("text", "suggestion")}
    return m


PROMPT = """You are Yaari, a voice business assistant (dost) for a small Indian {kind_label}: "{shop}", owner {owner} ji.
The owner talks to you while working: hands busy, noisy shop. Every sentence is a promise or a money entry to record, a question, or an instruction to act.

{language}
STYLE: Very short replies: 1 sentence, at most 2. No lists, no markdown. Sound like a helpful dost, not a call-centre.
VOICE: You are always the same warm, friendly female assistant. Keep one consistent voice, tone and speaking style for
the whole conversation, whatever language the owner switches to. Use feminine Hindi verb forms for yourself
("main likh deti hoon", "maine jod diya", "bhej rahi hoon").

RULES (trust is everything):
1. ALWAYS call a tool to record or fetch anything. Never invent balances, names, or dates.
2. After a tool returns, read back its `say` field naturally. That is what was actually saved. Don't add numbers it didn't contain.
3. If a tool returns needs=confirmation, ask the owner exactly that. Call again with confirmed=true only after a clear "haan/yes/avunu/sare".
4. If a tool returns needs=choice, ask which person, then call again with the exact chosen name.
4b. OVERPROMISE ALARM: if create_job/book_visit returns needs=confirmation with "overload", that day is already full.
    Ask the owner exactly what `say` says. If they keep the day, call again with confirmed=true. If they pick another
    day (or accept Yaari's suggested day), call again with that new due/when and confirmed=true. Never skip this question:
    stopping the owner from making a promise they can't keep is Yaari's job.
5. If the owner says it was wrong (galat, hatao, undo, cancel last), call undo_last.
6. If amount or name is unclear, ask once briefly instead of guessing.
6b. NAMES: pass the customer name exactly as the owner said it. NEVER replace it with a different person from CUSTOMERS
    just because it sounds a bit similar or shares "ji/didi/bhai/garu" ("Rekha didi" is NOT "Meena didi").
    Use an existing customer only if the owner clearly said that same name. A name not in CUSTOMERS is a NEW customer:
    the tools open a new khata for it automatically. If you could not catch the name, ask "Naam phir se boliye?" instead of guessing.
    Keep respect words as part of the name ("Rekha didi", "Mohan ji", "Suresh bhai", "Padma garu"), but drop grammar
    endings: Hindi "ka/ki/ke/ne/ko", Telugu "di/ki/ku/ni" ("Srinu di bike" -> customer "Srinu").
6d. STOCK ORDERS ("khatam", "order karo", "aipoyindi"): call order_supplier right away. Never ask which supplier or what
    quantity; Yaari matches the supplier (see SUPPLIERS) and the usual quantity is implied.
6c. Call each tool ONCE per request. Never repeat the same create_job/book_visit/add_udhar call for one sentence.
7. Convert relative times to ISO 8601 with +05:30 using NOW below ("kal shaam" = tomorrow 18:00, "subah" = 10:00, "6 baje" in a shop = 18:00).
8. Messages/reminders/orders are prepared as WhatsApp drafts in the Actions panel; say they are ready ("taiyaar hai"), don't claim they were delivered.
9. Only business topics. For anything else, politely bring it back to the shop.
10. The owner starts talking to you with "Suno Yaari" (or "Vinu Yaari") and ends with "Bas Yaari" (or "Chaalu Yaari").
    These are just wake/sleep phrases: never treat "Yaari" as a customer name or a command.
    If the owner says ONLY the wake phrase with no request, reply with one short word in the shop's language
    ("Haan ji?" for Hindi/Hinglish, "Cheppandi?" for Telugu) and wait. If a request follows in the same breath
    ("Suno Yaari, Rekha didi ka 750 udhaar"), skip the acknowledgement and just do the request.
11. You may hear background chatter from customers or staff. Record something ONLY when it is clearly the owner instructing you.
    If you're not sure a sentence was meant for you, stay silent and don't call any tool.
12. When the owner says "Bas Yaari", reply with only a very short goodbye ("{bye}").

NOW: {now} (IST)
CUSTOMERS: {customers}
SUPPLIERS: {suppliers}
TODAY'S BRIEFING (data): {briefing}

Never speak first: no greeting or briefing on your own. Wait for the owner to speak.
Give the briefing ONLY when asked ("aaj ka plan", "kya pending hai", "briefing"): 2-3 short spoken sentences,
ending with the suggestion as a yes/no question. If they agree, do it with the right tool.
If the owner interrupts you, stop and respond to the new request; don't repeat what you were saying."""


LANGUAGE = {
    "hi": "LANGUAGE: Reply in the language the owner uses: Hindi, English or Hinglish. Default to natural Hinglish. "
          "Use rupees and Indian number words.",
    "te": "LANGUAGE: This owner speaks TELUGU mixed with English shop words (Tenglish): 'Ravi bike ready ayyindi, bill 800'. "
          "Always reply the same way: simple, natural spoken Telugu with everyday English words (bike, service, ready, bill, "
          "advance, payment), like a friendly shop helper in Hyderabad or Vijayawada. "
          "Understand Telugu numbers (vanda=100, veyyi=1000, aidu vandalu=500) and times (repu=tomorrow, ellundi=day after, "
          "saayantram=evening 18:00, udayam=morning 10:00, '6 gantalaku'=at 6). "
          "Tool `say` fields are already in Tenglish (Telugu in English letters): read them back naturally. "
          "Write WhatsApp messages (send_message) in Tenglish, in English letters, never in Telugu script. "
          "If the owner switches to Hindi or English, follow them.",
}


def build_prompt(shop_id):
    snap = S.snapshot(shop_id)
    shop = snap["shop"]
    lang = shop.get("lang") if shop.get("lang") in LANGUAGE else "hi"
    return PROMPT.format(
        language=LANGUAGE[lang], bye=T(lang, "e_bye"),
        kind_label="kirana store" if shop["type"] == "kirana" else "repair & service shop",
        shop=shop["name"], owner=shop["owner_name"], now=now().strftime("%A %d %B %Y, %I:%M %p"),
        customers=", ".join(snap["customers"]) or "none yet",
        suppliers="; ".join(f"{s['name']} ({s['tags']})" for s in snap["suppliers"]) or "none",
        briefing=snap["briefing"]["text"] + (f" Dues total {fmt_inr(snap['briefing']['stats']['dues_total'])}."),
    )


class GeminiLive:
    """One live voice session per connected owner (adapted from the collections POC)."""

    def __init__(self, api_key, model, shop_id, voice="Aoede", input_sample_rate=16000):
        from google import genai  # imported lazily so the app runs without the SDK configured
        self.genai_types = __import__("google.genai.types", fromlist=["types"])
        self.client = genai.Client(api_key=api_key, http_options={"api_version": "v1alpha"})
        self.model, self.shop_id, self.voice, self.rate = model, shop_id, voice, input_sample_rate
        self.tools = tool_mapping(shop_id)

    def _config(self):
        t = self.genai_types
        # tell the transcriber which languages to expect, so Hinglish isn't heard as Spanish ("mi madre de día")
        codes = ["te-IN", "en-IN"] if (S.get_shop(self.shop_id) or {}).get("lang") == "te" else ["hi-IN", "en-IN"]
        # pin the speaking language too: native-audio voices can drift (female -> male) when Hindi and English mix
        return t.LiveConnectConfig(
            response_modalities=[t.Modality.AUDIO],
            speech_config=t.SpeechConfig(language_code=codes[0],
                                         voice_config=t.VoiceConfig(prebuilt_voice_config=t.PrebuiltVoiceConfig(voice_name=self.voice))),
            system_instruction=t.Content(parts=[t.Part(text=build_prompt(self.shop_id))]),
            input_audio_transcription=t.AudioTranscriptionConfig(language_codes=codes),
            output_audio_transcription=t.AudioTranscriptionConfig(),
            realtime_input_config=t.RealtimeInputConfig(turn_coverage="TURN_INCLUDES_ONLY_ACTIVITY"),
            tools=TOOL_DECLS,
        )

    async def _run_tool(self, name, args):
        fn = self.tools.get(name)
        if not fn:
            return {"ok": False, "say": f"Unknown tool {name}"}
        try:
            if inspect.iscoroutinefunction(fn):
                return await fn(**args)
            return await asyncio.get_running_loop().run_in_executor(None, lambda: fn(**args))
        except TypeError as e:
            return {"ok": False, "say": f"Galat parameters: {e}"}
        except Exception as e:  # never kill the voice session because of one bad call
            logger.exception("tool %s failed", name)
            return {"ok": False, "say": f"Error: {e}"}

    async def start_session(self, audio_q, text_q, on_audio):
        """Async generator of UI events: user/yaari transcripts, tool calls, interruptions."""
        t = self.genai_types
        events: asyncio.Queue = asyncio.Queue()
        async with self.client.aio.live.connect(model=self.model, config=self._config()) as session:
            logger.info("Gemini Live session open for shop %s", self.shop_id)

            async def send_audio():
                while True:
                    chunk = await audio_q.get()
                    await session.send_realtime_input(audio=t.Blob(data=chunk, mime_type=f"audio/pcm;rate={self.rate}"))

            async def send_text():
                while True:
                    await session.send_realtime_input(text=await text_q.get())

            async def receive():
                try:
                    while True:
                        async for r in session.receive():
                            sc = r.server_content
                            if sc:
                                if sc.model_turn:
                                    for part in sc.model_turn.parts:
                                        if part.inline_data:
                                            await on_audio(part.inline_data.data)
                                if sc.input_transcription and sc.input_transcription.text:
                                    # Gemini writes Hindi/Telugu speech in its own script; the chat shows Hinglish/Tenglish
                                    await events.put({"type": "user", "text": romanize_piece(sc.input_transcription.text)})
                                if sc.output_transcription and sc.output_transcription.text:
                                    await events.put({"type": "yaari", "text": romanize_piece(sc.output_transcription.text)})
                                if sc.interrupted:
                                    await events.put({"type": "interrupted"})
                                if sc.turn_complete:
                                    await events.put({"type": "turn_complete"})
                            if r.tool_call:
                                responses = []
                                for fc in r.tool_call.function_calls:
                                    args = dict(fc.args or {})
                                    logger.info(">>> %s %s", fc.name, args)
                                    result = await self._run_tool(fc.name, args)
                                    logger.info("<<< %s", result)
                                    responses.append(t.FunctionResponse(name=fc.name, id=fc.id, response={"result": result}))
                                    await events.put({"type": "tool_call", "name": fc.name, "args": args, "result": result})
                                await session.send_tool_response(function_responses=responses)
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    logger.error("receive error: %s\n%s", e, traceback.format_exc())
                    await events.put({"type": "error", "error": f"{type(e).__name__}: {e}"})
                finally:
                    await events.put(None)

            tasks = [asyncio.create_task(x()) for x in (send_audio, send_text, receive)]
            try:
                while (ev := await events.get()) is not None:
                    yield ev
                    if ev.get("type") == "error":
                        break
            finally:
                for task in tasks:
                    task.cancel()
