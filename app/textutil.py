"""Text helpers for Hinglish / Hindi voice input.

Browser speech recognition (hi-IN) returns Devanagari, people type in Latin
Hinglish, and Gemini passes Latin names. Everything is normalised to one
phonetic Latin form so "शर्मा जी", "Sharma ji" and "sharmaji" all match.
"""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now() -> datetime:
    return datetime.now(IST).replace(microsecond=0)


# ---------------------------------------------------------------- transliteration
_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
           "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऎ": "e", "ऒ": "o"}
_MATRAS = {"ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e",
           "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॆ": "e", "ॊ": "o"}
_CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh",
         "ज": "j", "झ": "jh", "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh",
         "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n", "प": "p",
         "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l",
         "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h", "ळ": "l", "ऱ": "r"}
_NUKTA = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "r", "ढ": "rh", "फ": "f"}
_SIGNS = {"ं": "n", "ँ": "n", "ः": "h"}
_DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}


def _translit_word(w: str, drop_final_schwa: bool = True) -> str:
    out, i, n = [], 0, len(w)
    last_inherent = False
    while i < n:
        c = w[i]
        if c in _CONS:
            nxt = w[i + 1] if i + 1 < n else ""
            val = _CONS[c]
            if nxt == "़":
                val = _NUKTA.get(c, val)
                i += 1
                nxt = w[i + 1] if i + 1 < n else ""
            out.append(val)
            if nxt in _MATRAS:
                out.append(_MATRAS[nxt])
                i += 1
                last_inherent = False
            elif nxt == "्":
                i += 1
                last_inherent = False
            else:
                out.append("a")
                last_inherent = True
        elif c in _VOWELS:
            out.append(_VOWELS[c]); last_inherent = False
        elif c in _MATRAS:
            out.append(_MATRAS[c]); last_inherent = False
        elif c in _SIGNS:
            out.append(_SIGNS[c]); last_inherent = False
        elif c in _DIGITS:
            out.append(_DIGITS[c]); last_inherent = False
        else:
            out.append(c); last_inherent = False
        i += 1
    s = "".join(out)
    # schwa deletion at word end: "कल" -> "kal", not "kala"
    if drop_final_schwa and last_inherent and len(s) > 2:
        s = s[:-1]
    return s


def _telugu_word(w: str) -> str:
    """Telugu and Devanagari share the ISCII layout (same offsets, block 0x0C00 vs 0x0900),
    so map each Telugu letter to its Devanagari twin and reuse the same transliterator.
    Telugu keeps the final vowel ("vanda", not "vand"), and a word-final anusvara is "m"
    ("సాయంత్రం" = saayantram, "శనివారం" = shanivaaram)."""
    s = _translit_word("".join(chr(ord(c) - 0x300) if "ఀ" <= c <= "౿" else c for c in w), drop_final_schwa=False)
    return s[:-1] + "m" if w.endswith("ం") else s


def translit(text: str) -> str:
    if re.search(r"[ఀ-౿]", text):
        text = re.sub(r"[ఀ-౿]+", lambda m: _telugu_word(m.group(0)), text)
    if not re.search(r"[ऀ-ॿ]", text):
        return text
    return re.sub(r"[ऀ-ॿ]+", lambda m: _translit_word(m.group(0)), text)


def norm(text: str) -> str:
    """Phonetic key: lowercase Latin, long vowels collapsed, punctuation removed."""
    s = translit(text or "").lower()
    s = re.sub(r"(?<=\d),(?=\d)", "", s)          # 1,200 -> 1200
    s = s.replace("₹", " ").replace("rs.", " ").replace("w", "v").replace("ph", "f").replace("q", "k")
    for a, b in (("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"), ("yy", "y")):
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9:. ]+", " ", s)
    s = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", s)
    return " ".join(_ALIAS.get(w, w) for w in s.split())


# English words as they come out of Telugu-script speech recognition ("బైక్" -> "baik"),
# mapped back to the English word so items, suppliers and keywords still match.
_ALIAS = {"baik": "bike", "baiku": "bike", "brek": "brake", "breku": "brake", "pyad": "pad", "pyadu": "pad",
          "sarvis": "service", "sarvisu": "service", "sarvising": "servicing", "aktiva": "activa", "yaktiva": "activa",
          "splendar": "splendor", "splendaru": "splendor", "palsar": "pulsar", "palsaru": "pulsar",
          "klach": "clutch", "kluch": "clutch", "plet": "plate", "pletu": "plate", "bil": "bill", "billu": "bill",
          "advans": "advance", "advansu": "advance", "ardar": "order", "ardaru": "order", "aardar": "order",
          "esi": "ac", "eisi": "ac", "tivi": "tv", "fridj": "fridge", "frij": "fridge", "kansal": "cancel",
          "kyansal": "cancel", "kyansil": "cancel", "delivari": "delivery", "pending": "pending", "pendingu": "pending",
          "plaan": "plan", "remaindar": "reminder", "rimaindar": "reminder", "rimaindaru": "reminder",
          "aayil": "oil", "ayil": "oil", "chen": "chain", "taiyaru": "tyre",
          "batari": "battery", "byatari": "battery", "gyas": "gas", "sar": "sir", "redi": "ready"}


_LOANWORDS = set(_ALIAS.values())


# English shop words as Hindi speech recognition spells them in Devanagari, back in English
_HI_LOAN = {"dilivar": "deliver", "dilivari": "delivery", "ordar": "order", "saplayar": "supplier", "redi": "ready",
            "sarvis": "service", "sarvising": "servicing", "baik": "bike", "remaindar": "reminder", "rimaindar": "reminder",
            "advans": "advance", "pement": "payment", "plan": "plan", "skor": "score", "kesh": "cash"}


# English shop words as Telugu speech transcripts spell them, back in English
_TE_LOAN = {"chenj": "change", "chenju": "change", "kanpresar": "compressor", "kampresar": "compressor",
            "kepaasitar": "capacitor", "kepasitar": "capacitor", "vaatsaap": "WhatsApp", "vaatsap": "WhatsApp",
            "mesej": "message", "mesejee": "message", "joopitar": "Jupiter", "jupitar": "Jupiter",
            "phrij": "fridge", "fridj": "fridge", "phridj": "fridge", "sarvees": "service", "sarvis": "service",
            "aktiva": "Activa", "plsar": "Pulsar", "palsar": "Pulsar", "glaamar": "Glamour", "glamar": "Glamour",
            "skootar": "scooter", "baik": "bike", "bil": "bill", "advaans": "advance", "pement": "payment",
            "ripeyar": "repair", "ripair": "repair", "riper": "repair", "ripeer": "repair", "aarder": "order", "ardar": "order", "aaradar": "order"}


def romanize(text: str, cap: bool = True) -> str:
    """Telugu- or Devanagari-script speech-recognition output -> readable Tenglish / Hinglish for the chat bubble:
    'రవి బైక్ బ్రేక్ ప్యాడ్ మార్చాలి' -> 'Ravi bike brake pad maarchaali', 'शर्मा जी का 450' -> 'Sharma ji ka 450'."""
    if not re.search(r"[ఀ-౿ऀ-ॿ]", text or ""):
        return text
    if not re.search(r"[ఀ-౿]", text):
        # Hindi: WhatsApp-style Hinglish ("sharma ji ka 450"), not a letter-by-letter spelling ("sharmaa jee kaa")
        words = [_HI_LOAN.get(w, w) for w in norm(text).split()]
        words = [w.capitalize() if i + 1 < len(words) and words[i + 1] in ("ji", "didi", "bhai", "bhaiya", "sir", "madam")
                 else w for i, w in enumerate(words)]
        s = " ".join(words)
        return s[:1].upper() + s[1:] if cap else s
    out = []
    for w in translit(text).split():
        core = w.strip(",.?!")
        n = norm(core)
        if core.lower() in _TE_LOAN:
            w = w.replace(core, _TE_LOAN[core.lower()])
        elif core and n in _LOANWORDS and n != core.lower():
            w = w.replace(core, n)
        out.append(w)
    s = " ".join(out)
    return s[:1].upper() + s[1:] if cap else s


def romanize_piece(text: str) -> str:
    """Gemini Live streams transcripts in small pieces (' शर्मा जी', ' ने 450'). Convert each piece to
    Hinglish/Tenglish but keep its surrounding spaces and don't capitalise, so the pieces still join up."""
    if not re.search(r"[ఀ-౿ऀ-ॿ]", text or ""):
        return text
    lead, core, trail = re.match(r"^(\s*)(.*?)(\s*)$", text, re.S).groups()
    return lead + romanize(core, cap=False) + trail


HONORIFICS = {"ji", "bhai", "bhaiya", "didi", "sir", "madam", "mam", "uncle", "anti", "aunty",
              "sahab", "saheb", "bhabhi", "beta", "mr", "mrs", "shri", "smt",
              "garu", "gari", "anna", "akka", "amma", "babu"}


def name_key(name: str) -> str:
    toks = [t for t in norm(name).split() if t not in HONORIFICS]
    return " ".join(toks) or norm(name)


# ---------------------------------------------------------------- numbers
_UNITS = {"ek": 1, "do": 2, "tin": 3, "char": 4, "panch": 5, "pach": 5, "che": 6, "chhe": 6,
          "chhah": 6, "sat": 7, "ath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12,
          "pandrah": 15, "bis": 20, "pachis": 25, "tis": 30, "chalis": 40, "pachas": 50,
          "sath": 60, "sattar": 70, "assi": 80, "nabbe": 90, "dedh": 1.5, "dhai": 2.5,
          "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
          "eight": 8, "nine": 9, "ten": 10, "twenty": 20, "fifty": 50,
          # Telugu
          "okati": 1, "oka": 1, "rendu": 2, "mudu": 3, "nalugu": 4, "aidu": 5, "aru": 6, "edu": 7,
          "enimidi": 8, "tommidi": 9, "padi": 10, "iravai": 20, "muppai": 30, "nalabhai": 40, "nalabai": 40,
          "yabhai": 50, "yabai": 50, "aravai": 60, "debbai": 70, "enabhai": 80, "enabai": 80, "tombhai": 90, "tombai": 90}
_MULT = {"sau": 100, "hundred": 100, "hajar": 1000, "hazar": 1000, "hajaar": 1000,
         "thousand": 1000, "lakh": 100000, "lac": 100000,
         "vanda": 100, "vandalu": 100, "vandala": 100, "veyyi": 1000, "veyi": 1000, "velu": 1000, "vela": 1000,
         "laksha": 100000, "lakshalu": 100000, "lakshala": 100000}


def words_to_numbers(s: str) -> str:
    """'do sau pachas' -> '250', 'saadhe teen hazaar' -> '3500', '2k' -> '2000'.
    Small number words alone are left as-is ('likh do' must not become 'likh 2')."""
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s?k\b", lambda m: str(int(float(m.group(1)) * 1000)), s)
    toks, out, i = s.split(), [], 0
    while i < len(toks):
        j, total, cur, used_mult, saadhe = i, 0.0, 0.0, False, False
        while j < len(toks):
            t = toks[j]
            if t in ("sadhe", "sade"):
                saadhe = True
            elif t in _UNITS:
                cur += _UNITS[t] + (0.5 if saadhe else 0); saadhe = False
            elif re.fullmatch(r"\d+(\.\d+)?", t) and j + 1 < len(toks) and toks[j + 1] in _MULT:
                cur += float(t) + (0.5 if saadhe else 0); saadhe = False
            elif t in _MULT:
                used_mult = True
                m = _MULT[t]
                if m == 100:
                    cur = (cur or 1) * 100
                else:
                    total += (cur or 1) * m; cur = 0
            else:
                break
            j += 1
        if used_mult and j > i:
            out.append(str(int(total + cur))); i = j
        else:
            out.append(toks[i]); i += 1
    return " ".join(out)


_NOT_MONEY = {"baje", "bje", "kilo", "kg", "bag", "bags", "bori", "packet", "paket", "litre",
              "liter", "ltr", "pis", "piece", "pcs", "din", "ghante", "ghanta", "minute",
              "mahine", "tarikh", "number", "dabba", "box", "am", "pm",
              # Telugu: "6 gantalaku" = at 6 o'clock, "2 rojullo" = in 2 days
              "gantalaku", "gantaki", "gantala", "ganta", "gantalu", "gantallo", "rojulu", "rojullo", "roju",
              "tedi", "tariku", "kilolu"}
# Telugu marks a clock time with a case ending: "6 ki" / "11 ku" = at 6 / at 11
_TE_AT = {"ki", "ku", "kalla"}


def is_clock(toks, k) -> bool:
    """'6 ki' in Telugu is a time (at 6), not 6 rupees."""
    t, nxt = toks[k], toks[k + 1] if k + 1 < len(toks) else ""
    return nxt in _TE_AT and t.isdigit() and 1 <= int(t) <= 12


def extract_amounts(s: str) -> list[int]:
    toks = s.split()
    found = []
    for k, t in enumerate(toks):
        if re.fullmatch(r"\d+(\.\d+)?", t):
            nxt = toks[k + 1] if k + 1 < len(toks) else ""
            prev = toks[k - 1] if k > 0 else ""
            if nxt in _NOT_MONEY or prev in ("tarikh",) or ":" in t or is_clock(toks, k):
                continue
            found.append(int(float(t)))
    return found


# ---------------------------------------------------------------- dates / times
_WEEKDAYS = {"monday": 0, "somvar": 0, "somavar": 0, "tuesday": 1, "mangalvar": 1, "mangalavar": 1,   # Devanagari keeps the "a"
             "wednesday": 2, "budhvar": 2, "budhavar": 2,
             "thursday": 3, "guruvar": 3, "virvar": 3, "friday": 4, "shukravar": 4,
             "saturday": 5, "shanivar": 5, "sunday": 6, "ravivar": 6, "itvar": 6,
             # Telugu
             "somavaram": 0, "mangalavaram": 1, "budhavaram": 2, "guruvaram": 3, "lakshmivaram": 3,
             "shukravaram": 4, "sukravaram": 4, "shanivaram": 5, "sanivaram": 5, "adivaram": 6, "aadivaram": 6}
_PERIOD = {"subah": (10, "am"), "savere": (9, "am"), "morning": (10, "am"), "dopahar": (14, "pm"),
           "dupahar": (14, "pm"), "afternoon": (14, "pm"), "sham": (18, "pm"), "evening": (18, "pm"),
           "rat": (20, "pm"), "night": (20, "pm"),
           # Telugu
           "udayam": (10, "am"), "poddunna": (9, "am"), "podduna": (9, "am"), "madhyahnam": (14, "pm"),
           "madhyanam": (14, "pm"), "sayantram": (18, "pm"), "sayantramu": (18, "pm"), "ratri": (20, "pm")}
_TOMORROW = ("kal", "tomorrow", "kl", "repu", "repe")
_DAY_AFTER = ("parso", "parson", "parason", "paraso", "ellundi")     # Devanagari "परसों" transliterates as "parason"
_TODAY = ("aj", "today", "abhi", "ivala", "ivale", "iroju", "eroju", "ipude", "ippude")


def parse_when(text: str, base: datetime | None = None) -> datetime | None:
    """Understands ISO strings and phrases like 'kal sham 6 baje', 'saturday 11 baje',
    'aaj', '2 ghante mein', 'tomorrow 5pm'. Returns None if no time info found."""
    if not text:
        return None
    base = base or now()
    raw = text.strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.astimezone(IST) if dt.tzinfo else dt.replace(tzinfo=IST)
    except ValueError:
        pass
    s = words_to_numbers(norm(raw))
    toks = s.split()
    m = re.search(r"(\d+)\s*(ghante|ghanta|hours?|hrs?|gantallo|gantalalo|gantalo)\b", s)
    if m:
        return base + timedelta(hours=int(m.group(1)))
    day, found = base.date(), False
    if any(t in toks for t in _DAY_AFTER):
        day, found = day + timedelta(days=2), True
    elif any(t in toks for t in _TOMORROW):
        day, found = day + timedelta(days=1), True
    elif any(t in toks for t in _TODAY):
        found = True
    for t in toks:
        if t in _WEEKDAYS:
            delta = (_WEEKDAYS[t] - base.weekday()) % 7 or 7
            day, found = base.date() + timedelta(days=delta), True
    period = next((_PERIOD[t] for t in toks if t in _PERIOD), None)
    hour, minute = None, 0
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(baje|bje|am|pm|o clock|oclock|gantalaku|gantaki|gantala|ki|ku)\b", s) or \
        re.search(r"\b(\d{1,2}):(\d{2})\b()", s)
    if m and m.group(3) in ("ki", "ku") and not 1 <= int(m.group(1)) <= 12:
        m = None                                       # "500 ki" is money, not a time
    if m:
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        suffix = m.group(3)
        if suffix == "pm" or (period and period[1] == "pm"):
            if hour < 12:
                hour += 12
        elif suffix != "am" and not period and 1 <= hour <= 7:
            hour += 12  # "6 baje" in a shop context means 6 pm
        found = True
    elif period:
        hour, found = period[0], True
    if not found:
        return None
    if hour is None:
        hour = 19 if day == base.date() else 18
    return datetime(day.year, day.month, day.day, min(hour, 23), minute, tzinfo=IST)


_TE_WEEKDAY = ["Somavaaram", "Mangalavaaram", "Budhavaaram", "Guruvaaram", "Sukravaaram", "Sanivaaram", "Aadivaaram"]


def fmt_when(dt: datetime | None, base: datetime | None = None, lang: str = "hi") -> str:
    if not dt:
        return ""
    base = base or now()
    d = (dt.date() - base.date()).days
    h = dt.hour
    h12 = h % 12 or 12
    t = f"{h12}:{dt.minute:02d}" if dt.minute else f"{h12}"
    if lang == "te":
        day = {0: "ivaala", 1: "repu", 2: "ellundi", -1: "ninna"}.get(d) or f"{_TE_WEEKDAY[dt.weekday()]} {dt.day} {dt.strftime('%b')}"
        period = "udayam" if h < 12 else "madhyaahnam" if h < 16 else "saayantram" if h < 20 else "raatri"
        return f"{day} {period} {t} gantalaku"
    day = {0: "aaj", 1: "kal", 2: "parso", -1: "kal (beeta)"}.get(d)
    if day is None:
        day = dt.strftime("%a %d %b")
    period = "subah" if h < 12 else "dopahar" if h < 16 else "shaam" if h < 20 else "raat"
    return f"{day} {period} {t} baje"


def fmt_day(dt: datetime, base: datetime | None = None, lang: str = "hi") -> str:
    """Just the day: 'kal' / 'repu' / 'Sat 05 Dec'."""
    d = (dt.date() - (base or now()).date()).days
    if lang == "te":
        return {0: "ivaala", 1: "repu", 2: "ellundi"}.get(d) or f"{_TE_WEEKDAY[dt.weekday()]} {dt.day} {dt.strftime('%b')}"
    return {0: "aaj", 1: "kal", 2: "parso"}.get(d) or dt.strftime("%a %d %b")


def fmt_inr(amount) -> str:
    n = int(round(float(amount or 0)))
    s, neg = str(abs(n)), n < 0
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"{'-' if neg else ''}₹{s}"
