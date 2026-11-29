"""Offline voice brain: Hinglish / Hindi (Devanagari) / Telugu commands -> services, used as the fallback when Gemini Live is not configured.

Used when GEMINI_API_KEY is not set. Speech comes from the browser (hi-IN or te-IN), replies are
spoken back by the browser in the shop's language. Keeps short multi-turn state per shop: pending
confirmations, "which Sharma?" clarifications, and "haan" after a suggestion.

Telugu works the same way as Hindi: Telugu script is transliterated to one phonetic Latin form
(textutil.translit), so the keyword sets below simply hold Hindi and Telugu words side by side.
"""
import difflib
import re

from . import services as S
from .db import db
from .i18n import shop_lang, t as T
from .textutil import _ALIAS, extract_amounts, is_clock, name_key, norm, parse_when, translit, words_to_numbers

LOANWORDS = set(_ALIAS.values())
CASE_ENDS = ("gariki", "garu", "gari", "nundi", "ki", "ku", "di", "ni")   # Telugu joins case endings: "రవికి" = Ravi + ki

PENDING: dict[int, dict] = {}

# Each set: Hindi/Hinglish words, then Telugu (as transliterated by textutil.norm)
YES = {"han", "ha", "haan", "yes", "pakka", "pka", "thik", "sahi", "confirm", "ok", "okay", "bilkul", "kar", "bhejo", "bhej", "hmm",
       "avunu", "aunu", "sare", "sari", "pampu", "pampandi", "cheyi", "cheyyi", "cheyandi", "rayi", "rayandi"}
NO = {"nahi", "nhi", "na", "no", "mat", "ruko", "rehne", "galat",
      "vaddu", "vadu", "ledu", "kadu", "agu", "aagu"}
UNDO = {"undo", "galat", "hatao", "hata", "mitao", "mita", "cancel",
        "tappu", "tisey", "tiseyi", "tiseyandi", "tisesey", "tiseseyi", "teesey"}
BRIEF = {"briefing", "plan", "summary", "report", "brif"}
DUES_Q = {"kiska", "kiske", "kaun", "kis", "sabka", "sabke", "list", "who", "kitno",
          "kisaka", "kisake", "sabaka", "sabake",                       # as Devanagari speech normalises

          "evaru", "evari", "evariki", "andari", "andariki", "andaru"}
MONEY_W = {"baki", "udhar", "udhari", "paisa", "paise", "dues", "owe", "hisab", "pending",
           "appu", "dabbu", "dabbulu", "lekka"}
REMIND = {"reminder", "remind", "yad", "tagada", "rimaindar", "gurtu", "gurthu"}
OPENING = {"purana", "purane", "pichla", "pichle", "opening", "carry", "pata"}
ORDER = {"khatam", "khatm", "order", "ordar", "mangva", "mangvao", "mangao", "mangvana", "supplier", "stock", "aipoyayi", "aipoyindi",
         "ayipoyindi", "ayipoyayi", "teppinchu", "teppinchandi", "teppinchali"}
PAY = {"diye", "die", "diya", "jama", "paid", "payment", "chukaya", "lautaye", "lautaya", "vapas", "mile", "mila", "received",
       "ichadu", "ichchadu", "icharu", "ichcharu", "ichindi", "ichchindi", "kattadu", "kattaru", "kattindi", "chellinchadu"}
UDHAR = {"udhar", "udhari", "credit", "likho", "likh", "khate", "khata", "liya", "lia", "liye", "saman",
         "appu", "rasko", "rasuko", "rayi", "rayandi", "tisukunnadu", "tisukundi", "tisukunnaru"}
READY = {"ready", "redi", "taiyar", "tayar", "tyar", "tayyar", "siddham", "sidham"}
DONE_P = ("le gaya", "le gaye", "le gayi", "deliver", "delivered", "pickup", "pick up", "de diya gadi", "done",
          "pahuncha diya", "pahucha diya", "pahunch gaya", "pahuch gaya", "pahunch gayi", "pahuch gayi", "bhej diya", "de aye",
          "dilivar ho gaya", "dilivar ho gayi", "dilivari ho gayi", "dilivar kar diya")          # Devanagari "डिलीवर" -> "dilivar"
# "deliver karna hai" / "kal bhejna hai" is a new promise, not a finished one
TODO_W = {"karna", "karana", "karni", "karne", "pahuchana", "pahunchana", "bhejna", "bhejana", "bhejni", "dena", "hoga", "chahiye"}
DELIVER_W = {"delivery", "deliver", "dilivar", "dilivari", "pahuchana", "pahunchana", "bhejna", "bhejana", "bhejni", "home", "hom"}
DONE_TE = re.compile(r"\b(?:tisuk\w*vel\w*|tisukel\w*|tiskel\w*|tisukupoy\w*|delivari ayi\w*)\b")  # "teesukellaadu" = took it away
JOB_W = {"service", "servicing", "repair", "thik", "badalna", "badlna", "lagana", "change", "fit", "banana",
         "silai", "delivery", "bhejna", "pahuchana", "mangvana", "karna", "check", "fitting", "dhulai", "wash",
         "marchali", "marchandi", "cheyali", "baguchey", "bagucheyali", "pettali", "veyali", "chudali"}
VISIT_W = {"ghar", "visit", "ghr", "vitla", "site", "intiki", "intlo", "inti", "illu"}
OTHER_DAY = {"dusra", "dusre", "agla", "agle", "alternative", "next", "vere", "inkoka", "inko", "maarchu", "marchu",
             "badlo", "badal", "shift", "aage"}
BY_W = {"tak", "lopu", "loga", "varaku", "kalla"}                 # "kal shaam tak" / "repu saayantram lopu"
HOW_MUCH = {"kitna", "kitne", "kitana", "kitane", "balance", "hisab", "baki", "entha", "enta"}
HONOR = r"(?:\s(?:ji|bhai|didi|sir|madam|bhaiya|uncle|aunty|saheb|sahab|garu|gari|anna|akka|amma))?"
WAKE = r"^\s*(?:suno|sun|सुनो|सुन|సునో|విను|వినండి|vinu|vinandi)?[\s,]*(?:yaari|yari|यारी|यारि|యారీ|యారి)[\s,.!?]*"
BYE = r"^\s*(?:bas|bus|बस|బస్|chalu|chaalu|చాలు)[\s,]+(?:yaari|yari|yaar|यारी|यार|యారీ|యారి)\b"


def _known_customer(shop_id, s):
    """Earliest customer name spoken in the sentence (fuzzy, works for Devanagari too)."""
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT name FROM customers WHERE shop_id=? AND kind='customer'", (shop_id,))]
    toks = s.split()
    hits = []
    for r in rows:
        first = name_key(r["name"]).split()[0] if name_key(r["name"]) else ""
        for i, tok in enumerate(toks):
            forms = [tok] + [tok[:-len(e)] for e in CASE_ENDS if tok.endswith(e) and len(tok) - len(e) >= 3]
            match = next((t for t in forms if t == first or (len(first) > 3 and difflib.SequenceMatcher(None, t, first).ratio() >= 0.84)), None)
            if match:
                hits.append((i, r["name"], match))
                break
    if not hits:
        return None
    hits.sort()
    same_pos = {h[1] for h in hits if h[0] == hits[0][0]}
    return hits[0][1] if len(same_pos) == 1 else hits[0][2]  # ambiguous token -> resolver asks "kaunse?"


def _latin(raw):
    """Devanagari speech ('अनीता जी') -> Hinglish as people write it ('anita ji'); a letter-by-letter
    transliteration ('aneetaa jee') would miss honorifics and supplier items. Other text: as before."""
    return norm(raw) if re.search(r"[ऀ-ॿ]", raw) else translit(raw)


def _new_name(raw):
    latin = re.sub(r"[^a-z0-9 ]", " ", _latin(raw).lower())
    latin = re.sub(r"\s+", " ", latin).strip()
    m = re.match(rf"^(?:(?:aaj|abhi|naya|new|ek|kotha)\s)?([a-z]+{HONOR})\s(?:ne|ka|ki|ke|ko|se|ku|di|ni|nundi)\b", latin)
    if not m:
        return None
    name = re.sub(r"aa\b", "a", m.group(1))
    return " ".join(w if w in ("ji", "bhai", "bhaiya", "didi", "sir", "garu", "anna", "akka") else w.capitalize() for w in name.split())


def _first_pos(toks, words):
    return min((i for i, t in enumerate(toks) if t in words), default=10**6)


def _call(shop_id, fn, **kw):
    res = getattr(S, fn)(shop_id, **kw)
    if res.get("needs") == "confirmation":
        p = res["pending"]
        PENDING[shop_id] = {"fn": p["fn"], "kw": {k: v for k, v in p.items() if k not in ("fn", "alt")} | {"confirmed": True},
                            "alt": p.get("alt")}              # overpromise alarm: Yaari's suggested lighter day
    elif res.get("needs") == "choice":
        PENDING[shop_id] = {"fn": fn, "kw": kw, "options": res["options"]}
    return res


def _job_money(s):
    toks = s.split()
    advance, amount = 0, 0
    for i, t in enumerate(toks):
        if t.isdigit():
            near = toks[max(0, i - 2): i + 3]
            if "advance" in near or "adv" in near:
                advance = int(t)
            elif toks[i + 1:i + 2] not in (["baje"], ["bje"], ["gantalaku"], ["gantaki"]) and not is_clock(toks, i):
                amount = amount or int(t)
    return amount, advance


def handle(shop_id: int, text: str) -> dict:
    lang = shop_lang(shop_id)
    raw = re.sub(WAKE, "", (text or "").strip(), flags=re.I)
    if not raw:
        return {"intent": "empty", "say": T(lang, "e_empty")}
    if re.match(BYE, raw, flags=re.I):
        PENDING.pop(shop_id, None)
        return {"intent": "bye", "say": T(lang, "e_bye")}
    s = words_to_numbers(norm(raw))
    toks = s.split()
    has = lambda ws: any(t in ws for t in toks)
    phrase = lambda *ps: any(f" {p} " in f" {s} " for p in ps)
    amounts = extract_amounts(s)

    # ---- follow-up turns: confirmation / clarification / "haan" after suggestion
    p = PENDING.pop(shop_id, None)
    if p:
        if "options" in p:
            pick = next((o for o in p["options"] if name_key(o) and all(w in toks for w in name_key(o).split())), None)
            if pick is None:
                for o in p["options"]:
                    if any(w in toks for w in name_key(o).split()[1:]):
                        pick = o
            if pick:
                return {"intent": p["fn"], **_call(shop_id, p["fn"], **(p["kw"] | {"customer": pick}))}
        elif p["fn"] == "create_job" and "alt" in p and len(toks) <= 8 and (parse_when(raw) or has(OTHER_DAY)):
            # overpromise alarm answered with a different day: "parso", "dusra din", "Monday subah"
            new_due = raw if parse_when(raw) else p["alt"]
            if new_due:
                return {"intent": "job", **_call(shop_id, "create_job", **(p["kw"] | {"due": new_due}))}
        elif len(toks) <= 4 and has(YES) and not has(NO):
            return {"intent": p["fn"], **_call(shop_id, p["fn"], **p["kw"])}
        elif len(toks) <= 4 and has(NO):
            return {"intent": "cancel", "say": T(lang, "e_cancel")}

    cust = _known_customer(shop_id, s)
    who = cust or _new_name(raw)

    if has(UNDO) and not amounts or phrase("last vala hatao", "pichli entry"):
        return {"intent": "undo", **S.undo_last(shop_id)}

    if has({"help", "madad", "kaise", "sahayam", "ela"}):
        return {"intent": "help", "say": T(lang, "e_help")}

    if has({"bharosa", "bharose", "trust", "score"}) or phrase("on time", "time pe", "time ki"):
        return {"intent": "bharosa", **S.bharosa_say(shop_id)}

    if has(BRIEF) or phrase("aj ka", "aj kya", "din ka", "kya pending", "kya kya",
                            "emi pending", "pending enti", "pending emiti", "pending emunnayi", "iroju pani", "ivala pani"):
        b = S.briefing(shop_id)
        sug = b.get("suggestion")
        if sug:
            kw = {"customer": sug["customer"]} | ({"message": sug["message"]} if sug.get("message") else {})
            PENDING[shop_id] = {"fn": sug["action"], "kw": kw}
        return {"intent": "briefing", "say": b["text"], "ok": True}

    if has(REMIND):
        target = "all" if (has({"sab", "sabko", "sabhi", "all", "andariki", "andaru"}) or not who) else who
        return {"intent": "reminder", **_call(shop_id, "send_reminder", customer=target)}

    if has(OPENING) and amounts:
        return _opening(shop_id, raw)

    if (has(DUES_Q) and has(MONEY_W)) or phrase("kitna baki", "kitna udhar", "kitana baki", "kitana udhar") and not cust:
        res = S.get_dues(shop_id)
        if res.get("dues"):
            PENDING[shop_id] = {"fn": "send_reminder", "kw": {"customer": "all"}}
        return {"intent": "dues", **res}

    if cust and not amounts and has(HOW_MUCH):
        return {"intent": "balance", **_call(shop_id, "get_balance", customer=cust)}

    if has(ORDER) and not cust:
        items = re.split(r"\b(?:khatam|khatm|order|ordar|ardar\w*|mangva\w*|manga\w*|a?y?ipoy\w*|teppinch\w*)\b", _latin(raw), flags=re.I)[0]
        items = re.sub(r"\b(ho gaya|ho gaye|ho gayi|hai|ka|ki|ke|supplier|ko|se|ku|pettu|cheyi)\b", " ", items, flags=re.I).strip(" ,.") or raw
        # Telugu-script English ("బ్రేక్ ప్యాడ్" -> "brek pyaad") back to "brake pad" so the supplier matches
        items = " ".join(norm(w) if norm(w) in LOANWORDS and norm(w) != w.lower() else w for w in items.split())
        return {"intent": "order", **_call(shop_id, "order_supplier", items=items)}

    if amounts and who and (has(PAY) or has(UDHAR) or "baki" in toks):
        pay_at, ud_at = _first_pos(toks, PAY), _first_pos(toks, UDHAR)
        if pay_at < ud_at:
            return {"intent": "payment", **_call(shop_id, "record_payment", customer=who, amount=amounts[0])}
        return {"intent": "udhar", **_call(shop_id, "add_udhar", customer=who, amount=amounts[0], note=raw)}

    when = parse_when(raw)
    if cust and (any(phrase(x) for x in DONE_P) or DONE_TE.search(s)) and not amounts and not when and not has(TODO_W):
        return {"intent": "job_done", **_call(shop_id, "update_job", customer=cust, status="done")}

    if cust and has(READY) and not has(BY_W) and not when:
        return {"intent": "job_ready", **_call(shop_id, "update_job", customer=cust, status="ready")}

    # a kirana "ghar pe ration pahuchana" is a home delivery, not a service visit
    delivery = (has(DELIVER_W) or has(VISIT_W)) and (S.get_shop(shop_id) or {}).get("type") == "kirana"
    if who and has(VISIT_W) and when and not delivery:
        amount, _ = _job_money(s)
        return {"intent": "visit", **_call(shop_id, "book_visit", customer=who, title=raw, when=raw, amount=amount)}

    if who and (has(BY_W) or has(READY) or has(JOB_W) or when or delivery):
        amount, advance = _job_money(s)
        title = re.split(r"[,।]", raw)[0].strip() or raw
        return {"intent": "job", **_call(shop_id, "create_job", customer=who, title=title, due=raw if when else "",
                                         amount=amount, advance=advance, kind="delivery" if delivery else "job")}

    if cust and not amounts:
        return {"intent": "balance", **_call(shop_id, "get_balance", customer=cust)}

    return {"intent": "unknown", "say": T(lang, "e_unknown") + T(lang, "e_help")}


def _opening(shop_id, raw):
    """'Purana hisaab: Sharma ji 1200, Gupta ji 500 aur Meena 300' / 'Paata baaki: Ravi 1200, Deepak 500'."""
    lang = shop_lang(shop_id)
    latin = words_to_numbers(re.sub(r"[^a-z0-9, ]", " ", translit(raw).lower().replace("₹", " ")))
    latin = re.sub(r"(?<=\d),(?=\d)", "", latin)
    stop = {"purana", "puraana", "purane", "hisab", "hisaab", "ka", "ki", "ke", "hai", "baki", "baaki", "likho", "likh",
            "lo", "pichla", "pichle", "pehle", "opening", "balance", "rs", "rupaye", "rupees", "udhar", "udhaar", "the", "tha",
            "pata", "paata", "baakii", "rasko", "rayi", "lekka", "ku", "ki"}
    done, says = [], []
    for seg in re.split(r",|\baur\b|\band\b|\bmariyu\b|;", latin):
        m = re.search(r"\d+", seg)
        name = " ".join(w for w in re.sub(r"\d+", " ", seg).split() if w not in stop)
        if m and name:
            r = S.add_opening_balance(shop_id, customer=name, amount=int(m.group(0)))
            if r.get("ok"):
                done.append(r)
            says.append(r["say"])
    if not done:
        return {"intent": "opening", "say": T(lang, "e_opening_help")}
    total = sum(d["amount"] for d in done)
    return {"intent": "opening", "ok": True, "say": T(lang, "e_opening", n=len(done), total=S.fmt_inr(total)) + " ".join(says)}
