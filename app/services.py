"""Yaari business logic: every spoken promise becomes a record, and Yaari acts on it.

Every public function takes shop_id first and returns a dict with a short `say` line in the
shop's language (Hinglish or Telugu, see i18n.py). Voice replies read back what the database
stored, not what the model heard.
"""
import difflib
import json
import secrets
from datetime import datetime, timedelta
from urllib.parse import quote

from .db import db, hash_pin, seed, DEMO_SHOPS
from .i18n import LANGS, shop_lang, t as T
from .textutil import fmt_day, fmt_inr, fmt_when, name_key, norm, now, parse_when

CONFIRM_ABOVE = 2000  # udhar above this needs a spoken "haan"


# ------------------------------------------------------------------ auth
def login(phone: str, pin: str):
    with db() as c:
        row = c.execute("SELECT id FROM shops WHERE phone=? AND pin_hash=?", (phone.strip(), hash_pin(pin.strip()))).fetchone()
        if not row:
            return None
        return _new_session(c, row["id"])


def demo_login(shop_type: str):
    """'Demo kholo': every visitor starts from the same clean sample data, in Hinglish.
    (Logging in with the demo phone + PIN does not reset, so earlier entries can still be checked.)"""
    info = DEMO_SHOPS.get(shop_type)
    if not info:
        return None
    token = login(info["phone"], "1234")
    if token:
        sid = shop_for_token(token)["id"]
        with db() as c:
            c.execute("UPDATE shops SET lang='hi' WHERE id=?", (sid,))
        reset_demo(sid)
    return token


def register(name: str, shop_type: str, owner: str, phone: str, pin: str, lang: str = "hi"):
    if shop_type not in ("kirana", "service") or not (phone.isdigit() and len(phone) == 10) or len(pin) != 4:
        return None, "Shop type, 10-digit phone and 4-digit PIN chahiye"
    with db() as c:
        if c.execute("SELECT 1 FROM shops WHERE phone=?", (phone,)).fetchone():
            return None, "Is number se shop pehle se registered hai"
        sid = c.execute("INSERT INTO shops(name,type,owner_name,phone,pin_hash,lang) VALUES (?,?,?,?,?,?)",
                        (name.strip(), shop_type, owner.strip(), phone, hash_pin(pin), lang if lang in LANGS else "hi")).lastrowid
        return _new_session(c, sid), None


def shop_wall(limit: int = 8):
    """Public 'already on Yaari' list for the home page: shop name, type and city only.
    Never owner names, phone numbers or anything from the khata."""
    with db() as c:
        rows = c.execute("SELECT id, name, type, city, lang FROM shops ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        count, top = c.execute("SELECT COUNT(*), COALESCE(MAX(id), 0) FROM shops").fetchone()
    return {"count": count, "next_no": top + 1,
            "recent": [{"no": r["id"], "name": r["name"], "type": r["type"], "city": r["city"] or "", "lang": r["lang"]} for r in rows]}


def set_language(shop_id, lang):
    if lang not in LANGS:
        raise ValueError("Unknown language")
    with db() as c:
        c.execute("UPDATE shops SET lang=? WHERE id=?", (lang, shop_id))
    shop = get_shop(shop_id)
    if shop["phone"] in [s["phone"] for s in DEMO_SHOPS.values()]:
        reset_demo(shop_id)          # demo shop: reload the sample jobs/messages written in the new language
    return {"ok": True, "lang": lang}


def _new_session(c, shop_id):
    token = secrets.token_urlsafe(24)
    c.execute("INSERT INTO sessions(token,shop_id,created_at) VALUES (?,?,?)", (token, shop_id, now().isoformat()))
    return token


def shop_for_token(token: str):
    if not token:
        return None
    with db() as c:
        row = c.execute("SELECT s.* FROM sessions x JOIN shops s ON s.id=x.shop_id WHERE x.token=?", (token,)).fetchone()
        return dict(row) if row else None


def get_shop(shop_id):
    with db() as c:
        return dict(c.execute("SELECT * FROM shops WHERE id=?", (shop_id,)).fetchone())


def reset_demo(shop_id):
    shop = get_shop(shop_id)
    if shop["phone"] not in [s["phone"] for s in DEMO_SHOPS.values()]:
        return {"ok": False, "say": "Sirf demo shop reset ho sakti hai"}
    with db() as c:
        seed(c, only_type=shop["type"], lang=shop.get("lang") or "hi")
    run_automations()
    return {"ok": True, "say": T(shop_lang(shop_id), "reset_done")}


# ------------------------------------------------------------------ helpers
class Ambiguous(Exception):
    def __init__(self, options):
        self.options = options


class Say(LookupError):
    """An error the owner should hear, as an i18n key + values."""
    def __init__(self, key, **kw):
        super().__init__(key)
        self.key, self.kw = key, kw


def _customers(c, shop_id, kind="customer"):
    return [dict(r) for r in c.execute("SELECT * FROM customers WHERE shop_id=? AND kind=?", (shop_id, kind))]


def _match(rows, name):
    key = name_key(name)
    if not key:
        return []
    exact = [r for r in rows if name_key(r["name"]) == key]
    if exact:
        return exact
    spoken = set(key.split())
    # "Gupta" may mean "Sunil Gupta", but "Ravi Verma" must NOT silently become existing "Ravi"
    partial = [r for r in rows if spoken <= set(name_key(r["name"]).split())]
    if partial:
        return partial
    keys = {name_key(r["name"]): r for r in rows}
    close = difflib.get_close_matches(key, list(keys), n=3, cutoff=0.86)  # strict: Raju must not become Ramu
    return [keys[k] for k in close]


def _resolve(c, shop_id, name, create=False, kind="customer"):
    """Find a customer by spoken name. Returns (row, is_new). Raises Ambiguous."""
    name = (name or "").strip()
    if not name:
        raise Say("need_name")
    hits = _match(_customers(c, shop_id, kind), name)
    if len(hits) == 1:
        return hits[0], False
    if len(hits) > 1:
        raise Ambiguous([h["name"] for h in hits])
    if not create:
        raise Say("not_found", name=name, what_key="w_supplier" if kind == "supplier" else "w_customer")
    pretty = " ".join(w if w.lower() in ("ji", "bhai", "didi", "sir", "garu", "anna", "akka") else w.capitalize() for w in name.split())
    cid = c.execute("INSERT INTO customers(shop_id,name,phone,kind,created_at) VALUES (?,?,?,?,?)",
                    (shop_id, pretty, "", kind, now().isoformat())).lastrowid
    return dict(c.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()), True


def _balance(c, shop_id, cid):
    r = c.execute("""SELECT COALESCE(SUM(CASE WHEN kind='payment' THEN -amount ELSE amount END),0) b
                     FROM ledger WHERE shop_id=? AND customer_id=? AND undone=0""", (shop_id, cid)).fetchone()
    return int(r["b"])


def _history(c, shop_id, tbl, row_id, op, label, prev=None):
    c.execute("INSERT INTO history(shop_id,tbl,row_id,op,prev,label,created_at) VALUES (?,?,?,?,?,?,?)",
              (shop_id, tbl, row_id, op, prev, label, now().isoformat()))


def _wa(phone, text):
    return f"https://wa.me/91{phone}?text={quote(text)}" if phone else ""


def _action(c, shop_id, kind, title, message="", to=None, status="pending"):
    link = _wa(to.get("phone"), message) if (to and message) else ""
    c.execute("INSERT INTO actions(shop_id,kind,title,message,to_name,wa_link,status,created_at) VALUES (?,?,?,?,?,?,?,?)",
              (shop_id, kind, title, message, to["name"] if to else "", link, status, now().isoformat()))


def _safe(fn):
    """Turn lookup/ambiguity errors into spoken clarification questions, in the shop's language."""
    def wrap(*a, **kw):
        try:
            return fn(*a, **kw)
        except Ambiguous as e:
            lang = shop_lang(a[0])
            return {"ok": False, "needs": "choice", "options": e.options,
                    "say": T(lang, "choice", opts=T(lang, "or").join(e.options))}
        except Say as e:
            lang = shop_lang(a[0])
            extra = {"what": T(lang, e.kw["what_key"])} if "what_key" in e.kw else {}
            return {"ok": False, "say": T(lang, e.key, **{k: v for k, v in e.kw.items() if k != "what_key"}, **extra)}
        except (LookupError, ValueError) as e:
            return {"ok": False, "say": str(e)}
    wrap.__name__, wrap.__doc__ = fn.__name__, fn.__doc__
    return wrap


def _amount(x):
    try:
        v = int(round(float(str(x).replace(",", "").replace("₹", ""))))
    except (TypeError, ValueError):
        raise Say("amt_unclear")
    if v <= 0:
        raise Say("amt_zero")
    return v


def _shop_sign(c, shop_id):
    s = c.execute("SELECT name FROM shops WHERE id=?", (shop_id,)).fetchone()
    return s["name"] if s else "Yaari"


# ------------------------------------------------------------------ khata (money promises)
@_safe
def add_udhar(shop_id, customer, amount, note="", confirmed=False):
    lang = shop_lang(shop_id)
    amt = _amount(amount)
    with db() as c:
        if amt > CONFIRM_ABOVE and not confirmed:
            try:
                row, _ = _resolve(c, shop_id, customer)
            except LookupError:
                row = {"name": customer}
            return {"ok": False, "needs": "confirmation", "pending": {"fn": "add_udhar", "customer": customer, "amount": amt, "note": note},
                    "say": T(lang, "udhar_confirm", amt=fmt_inr(amt), name=row["name"])}
        row, new = _resolve(c, shop_id, customer, create=True)
        lid = c.execute("INSERT INTO ledger(shop_id,customer_id,kind,amount,note,created_at) VALUES (?,?,?,?,?,?)",
                        (shop_id, row["id"], "udhar", amt, note, now().isoformat())).lastrowid
        _history(c, shop_id, "ledger", lid, "insert", T(lang, "h_udhar", name=row["name"], amt=fmt_inr(amt)))
        bal = _balance(c, shop_id, row["id"])
    prefix = T(lang, "new_cust", name=row["name"]) if new else ""
    return {"ok": True, "customer": row["name"], "amount": amt, "balance": bal,
            "say": prefix + T(lang, "udhar_added", name=row["name"], amt=fmt_inr(amt), bal=fmt_inr(bal))}


@_safe
def record_payment(shop_id, customer, amount, note=""):
    lang = shop_lang(shop_id)
    amt = _amount(amount)
    with db() as c:
        row, _ = _resolve(c, shop_id, customer)
        lid = c.execute("INSERT INTO ledger(shop_id,customer_id,kind,amount,note,created_at) VALUES (?,?,?,?,?,?)",
                        (shop_id, row["id"], "payment", amt, note, now().isoformat())).lastrowid
        _history(c, shop_id, "ledger", lid, "insert", T(lang, "h_paid", name=row["name"], amt=fmt_inr(amt)))
        bal = _balance(c, shop_id, row["id"])
    tail = (T(lang, "paid_left", bal=fmt_inr(bal)) if bal > 0 else T(lang, "paid_clear") if bal == 0
            else T(lang, "paid_adv", amt=fmt_inr(-bal)))
    return {"ok": True, "customer": row["name"], "amount": amt, "balance": bal,
            "say": T(lang, "paid", name=row["name"], amt=fmt_inr(amt), tail=tail)}


@_safe
def add_opening_balance(shop_id, customer, amount, confirmed=True):
    """'Purana hisaab' onboarding: carry over dues from the paper notebook."""
    lang = shop_lang(shop_id)
    amt = _amount(amount)
    with db() as c:
        row, new = _resolve(c, shop_id, customer, create=True)
        lid = c.execute("INSERT INTO ledger(shop_id,customer_id,kind,amount,note,created_at) VALUES (?,?,?,?,?,?)",
                        (shop_id, row["id"], "opening", amt, "purana hisaab", now().isoformat())).lastrowid
        _history(c, shop_id, "ledger", lid, "insert", T(lang, "h_opening", name=row["name"], amt=fmt_inr(amt)))
        bal = _balance(c, shop_id, row["id"])
    return {"ok": True, "customer": row["name"], "amount": amt, "balance": bal,
            "say": T(lang, "opening", name=row["name"], amt=fmt_inr(amt))}


@_safe
def get_balance(shop_id, customer):
    lang = shop_lang(shop_id)
    with db() as c:
        row, _ = _resolve(c, shop_id, customer)
        bal = _balance(c, shop_id, row["id"])
        last = c.execute("SELECT created_at FROM ledger WHERE shop_id=? AND customer_id=? AND kind='payment' AND undone=0 ORDER BY id DESC LIMIT 1",
                         (shop_id, row["id"])).fetchone()
    extra = ""
    if last:
        days = (now() - datetime.fromisoformat(last["created_at"])).days
        extra = T(lang, "last_pay_days", days=days) if days else T(lang, "last_pay_today")
    say = T(lang, "bal", name=row["name"], bal=fmt_inr(bal), extra=extra) if bal > 0 else T(lang, "bal_zero", name=row["name"])
    return {"ok": True, "customer": row["name"], "balance": bal, "say": say}


def dues_list(shop_id):
    with db() as c:
        rows = c.execute("""SELECT cu.id, cu.name, cu.phone,
                 SUM(CASE WHEN l.kind='payment' THEN -l.amount ELSE l.amount END) bal,
                 MAX(CASE WHEN l.kind!='payment' THEN l.created_at END) last_udhar,
                 MAX(CASE WHEN l.kind='payment' THEN l.created_at END) last_payment
               FROM ledger l JOIN customers cu ON cu.id=l.customer_id
               WHERE l.shop_id=? AND l.undone=0 GROUP BY cu.id HAVING bal>0 ORDER BY bal DESC""", (shop_id,)).fetchall()
    out = []
    for r in rows:
        ref = r["last_payment"] or r["last_udhar"]
        days = (now() - datetime.fromisoformat(ref)).days if ref else 0
        out.append({"id": r["id"], "name": r["name"], "phone": r["phone"], "balance": int(r["bal"]), "days": days})
    return out


def get_dues(shop_id):
    lang = shop_lang(shop_id)
    dues = dues_list(shop_id)
    if not dues:
        return {"ok": True, "dues": [], "total": 0, "say": T(lang, "dues_none")}
    total = sum(d["balance"] for d in dues)
    top = ", ".join(f"{d['name']} {fmt_inr(d['balance'])}" for d in dues[:4])
    more = T(lang, "and_more", n=len(dues) - 4) if len(dues) > 4 else ""
    return {"ok": True, "dues": dues, "total": total,
            "say": T(lang, "dues", total=fmt_inr(total), top=top, more=more)}


@_safe
def send_reminder(shop_id, customer="all"):
    lang = shop_lang(shop_id)
    with db() as c:
        sign = _shop_sign(c, shop_id)
        targets = []
        if norm(customer) in ("all", "sab", "sabko", "sabhi", "everyone", "andariki", "andaru", ""):
            targets = [d for d in dues_list(shop_id) if d["balance"] > 0]
        else:
            row, _ = _resolve(c, shop_id, customer)
            bal = _balance(c, shop_id, row["id"])
            if bal <= 0:
                return {"ok": True, "say": T(lang, "remind_not_needed", name=row["name"])}
            targets = [{"name": row["name"], "phone": row["phone"], "balance": bal}]
        for t in targets:
            msg = T(lang, "remind_msg", name=t["name"], sign=sign, bal=fmt_inr(t["balance"]))
            _action(c, shop_id, "reminder", T(lang, "remind_title", name=t["name"], bal=fmt_inr(t["balance"])), msg, t)
    if not targets:
        return {"ok": True, "say": T(lang, "nobody_due")}
    names = ", ".join(t["name"] for t in targets[:3]) + (T(lang, "and_more", n=len(targets) - 3) if len(targets) > 3 else "")
    return {"ok": True, "count": len(targets), "say": T(lang, "remind_ready", names=names)}


# ------------------------------------------------------------------ jobs / visits / deliveries (time promises)
_ITEMS = ["splendor", "activa", "pulsar", "scooty", "bike", "gadi", "bandi", "car", "ac", "fridge", "tv", "cooler",
          "washing machine", "mobile", "phone", "inverter", "geyser", "ration", "delivery"]


def _guess_item(text, customer_tags=""):
    t = norm(text)
    for it in _ITEMS:
        if f" {it} " in f" {t} ":
            return it.title() if it not in ("ac", "tv") else it.upper()
    return (customer_tags or "").split(",")[0].strip()


CAPACITY = {"service": 4, "kirana": 3}     # promises per day a small shop can usually keep
GRACE = timedelta(minutes=15)


def _day_load(c, shop_id, day):
    return c.execute("SELECT COUNT(*) n FROM jobs WHERE shop_id=? AND status='open' AND due_at LIKE ?",
                     (shop_id, day.isoformat() + "%")).fetchone()["n"]


def _overpromise(c, shop_id, due_dt):
    """Overpromise alarm: is that day already full? Returns (count, a lighter slot) or None."""
    shop = c.execute("SELECT type FROM shops WHERE id=?", (shop_id,)).fetchone()
    cap = CAPACITY.get(shop["type"] if shop else "", 4)
    n = _day_load(c, shop_id, due_dt.date())
    if n < cap:
        return None
    for d in range(1, 8):
        alt = due_dt + timedelta(days=d)
        if _day_load(c, shop_id, alt.date()) < cap:
            return n, alt
    return n, None


@_safe
def create_job(shop_id, customer, title, due="", amount=0, advance=0, kind="job", item="", confirmed=False):
    lang = shop_lang(shop_id)
    with db() as c:
        due_dt = parse_when(due) if due else None
        if due_dt and not confirmed and kind in ("job", "visit", "delivery"):
            busy = _overpromise(c, shop_id, due_dt)
            if busy:
                n, alt = busy
                late = bharosa(shop_id)["late"]
                day = fmt_day(due_dt, lang=lang)
                say = T(lang, "overload", day=day, n=n, late=T(lang, "overload_late", late=late) if late else "",
                        alt=fmt_when(alt, lang=lang) if alt else T(lang, "overload_noalt"))
                return {"ok": False, "needs": "confirmation", "overload": n,
                        "pending": {"fn": "create_job", "customer": customer, "title": title, "due": due, "amount": amount,
                                    "advance": advance, "kind": kind, "item": item, "alt": alt.isoformat() if alt else ""},
                        "say": say}
        row, new = _resolve(c, shop_id, customer, create=True)
        item = item or _guess_item(title, row.get("tags", ""))
        ts = now().isoformat()
        jid = c.execute("""INSERT INTO jobs(shop_id,customer_id,kind,title,item,amount,advance,due_at,status,created_at,updated_at)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                        (shop_id, row["id"], kind, title.strip(), item, int(amount or 0), int(advance or 0),
                         due_dt.isoformat() if due_dt else None, "open", ts, ts)).lastrowid
        _history(c, shop_id, "jobs", jid, "insert", f"{row['name']}: {title}")
    label = T(lang, {"visit": "lbl_visit", "delivery": "lbl_delivery"}.get(kind, "lbl_job"))
    w = fmt_when(due_dt, lang=lang) if due_dt else ""
    if lang == "te" and kind == "job":
        w = w.removesuffix("ku")                       # "6 gantalaku" + "lopu" -> "6 gantala lopu"
    when = T(lang, "by_when", when=w) if due_dt and kind == "job" else f", {w}" if due_dt else ""
    money = f", {fmt_inr(amount)}" if amount else ""
    adv = T(lang, "adv", amt=fmt_inr(advance)) if advance else ""
    ask = "" if due_dt else T(lang, "ask_when")
    return {"ok": True, "job_id": jid, "customer": row["name"], "due": due_dt.isoformat() if due_dt else None,
            "say": f"{label}: {row['name']}{' ' + item if item else ''}{when}{money}{adv}.{ask}"}


@_safe
def book_visit(shop_id, customer, title, when, amount=0, confirmed=False):
    return create_job(shop_id, customer, title, due=when, amount=amount, kind="visit", confirmed=confirmed)


def bharosa(shop_id, days=30):
    """Bharosa score: of the promises due in the last `days` days, how many were met on time."""
    t = now()
    with db() as c:
        rows = c.execute("""SELECT due_at, ready_at FROM jobs WHERE shop_id=? AND status!='cancelled'
                            AND due_at IS NOT NULL AND due_at BETWEEN ? AND ?""",
                         (shop_id, (t - timedelta(days=days)).isoformat(), t.isoformat())).fetchall()
    kept = sum(1 for r in rows if r["ready_at"] and datetime.fromisoformat(r["ready_at"]) <= datetime.fromisoformat(r["due_at"]) + GRACE)
    total = len(rows)
    return {"kept": kept, "total": total, "late": total - kept, "days": days,
            "pct": round(100 * kept / total) if total else None}


def bharosa_say(shop_id):
    lang = shop_lang(shop_id)
    b = bharosa(shop_id)
    if b["total"] < 3:
        return {"ok": True, **b, "say": T(lang, "bharosa_none")}
    return {"ok": True, **b, "say": T(lang, "bharosa", kept=b["kept"], total=b["total"], pct=b["pct"])}


def _find_job(c, shop_id, customer, item=""):
    row, _ = _resolve(c, shop_id, customer)
    jobs = [dict(j) for j in c.execute("SELECT * FROM jobs WHERE shop_id=? AND customer_id=? AND status IN ('open','ready') ORDER BY id DESC",
                                       (shop_id, row["id"]))]
    if item:
        k = norm(item)
        jobs = [j for j in jobs if k in norm(j["item"] + " " + j["title"])] or jobs
    if not jobs:
        raise Say("no_open_job", name=row["name"])
    return row, jobs[0]


@_safe
def update_job(shop_id, customer, status, item=""):
    """status: ready | done | cancelled. Marking ready messages the customer automatically."""
    lang = shop_lang(shop_id)
    status = {"delivered": "done", "complete": "done", "completed": "done", "cancel": "cancelled"}.get(status, status)
    if status not in ("ready", "done", "cancelled"):
        raise Say("bad_status")
    with db() as c:
        row, job = _find_job(c, shop_id, customer, item)
        c.execute("UPDATE jobs SET status=?, updated_at=? WHERE id=?", (status, now().isoformat(), job["id"]))
        if status in ("ready", "done") and not job.get("ready_at"):      # the moment the promise was kept
            c.execute("UPDATE jobs SET ready_at=? WHERE id=?", (now().isoformat(), job["id"]))
        _history(c, shop_id, "jobs", job["id"], "status", f"{job['title']} → {status}", prev=job["status"])
        due_amt = max(job["amount"] - job["advance"], 0)
        say = T(lang, "st_" + status, title=job["title"])
        if status == "ready":
            sign = _shop_sign(c, shop_id)
            bill = ""
            if job["amount"]:
                bill = T(lang, "bill", amt=fmt_inr(job["amount"])) + (
                    T(lang, "bill_adv", adv=fmt_inr(job["advance"]), due=fmt_inr(due_amt)) if job["advance"] else ".")
            thing = job["item"] or T(lang, "thing")
            msg = T(lang, "ready_msg", name=row["name"], thing=thing, bill=bill, sign=sign)
            _action(c, shop_id, "message", T(lang, "ready_title", name=row["name"]), msg, row)
            say += T(lang, "ready_wa", name=row["name"])
    return {"ok": True, "job_id": job["id"], "status": status, "say": say}


def list_jobs(shop_id, include_done=False):
    lang = shop_lang(shop_id)
    q = """SELECT j.*, cu.name customer, cu.phone FROM jobs j JOIN customers cu ON cu.id=j.customer_id
           WHERE j.shop_id=? {} ORDER BY CASE j.status WHEN 'open' THEN 0 WHEN 'ready' THEN 1 ELSE 2 END,
           COALESCE(j.due_at,'9999') LIMIT 60"""
    with db() as c:
        rows = [dict(r) for r in c.execute(q.format("" if include_done else "AND j.status IN ('open','ready')"), (shop_id,))]
    t = now()
    for r in rows:
        d = datetime.fromisoformat(r["due_at"]) if r["due_at"] else None
        r["due_label"] = fmt_when(d, lang=lang) if d else T(lang, "no_time")
        r["overdue"] = bool(d and d < t and r["status"] == "open")
    return rows


# ------------------------------------------------------------------ suppliers
@_safe
def order_supplier(shop_id, items, supplier=""):
    lang = shop_lang(shop_id)
    with db() as c:
        sups = _customers(c, shop_id, "supplier")
        if not sups:
            raise Say("no_supplier")
        if supplier:
            sup, _ = _resolve(c, shop_id, supplier, kind="supplier")
        else:
            words = set(norm(items).split())
            score = lambda s: len(words & {norm(t) for t in s["tags"].split(",")}) + sum(
                1 for t in s["tags"].split(",") if " " in t and norm(t) in norm(items))
            sup = max(sups, key=score)
            if score(sup) == 0:
                raise Say("which_supplier", items=items, names=", ".join(s["name"] for s in sups))
        oid = c.execute("INSERT INTO orders(shop_id,supplier_id,items,status,created_at) VALUES (?,?,?,?,?)",
                        (shop_id, sup["id"], items, "sent", now().isoformat())).lastrowid
        _history(c, shop_id, "orders", oid, "insert", T(lang, "h_order", sup=sup["name"], items=items))
        sign = _shop_sign(c, shop_id)
        if not any(ch.isdigit() for ch in items):          # "rice bags khatam": the supplier sends the usual quantity
            items = f"{items} ({'eppudu laage quantity' if lang == 'te' else 'hamesha wali quantity'})"
        msg = T(lang, "order_msg", sup=sup["name"], sign=sign, items=items)
        _action(c, shop_id, "order", T(lang, "order_title", sup=sup["name"], items=items), msg, sup)
    return {"ok": True, "supplier": sup["name"], "say": T(lang, "order_say", sup=sup["name"], items=items)}


@_safe
def send_message(shop_id, customer, message):
    lang = shop_lang(shop_id)
    with db() as c:
        row, _ = _resolve(c, shop_id, customer)
        _action(c, shop_id, "message", T(lang, "msg_title", name=row["name"]), message, row)
    return {"ok": True, "say": T(lang, "msg_ready", name=row["name"])}


# ------------------------------------------------------------------ undo
def undo_last(shop_id):
    lang = shop_lang(shop_id)
    with db() as c:
        h = c.execute("SELECT * FROM history WHERE shop_id=? AND undone=0 ORDER BY id DESC LIMIT 1", (shop_id,)).fetchone()
        if not h:
            return {"ok": False, "say": T(lang, "undo_none")}
        if h["tbl"] == "ledger":
            c.execute("UPDATE ledger SET undone=1 WHERE id=?", (h["row_id"],))
        elif h["tbl"] == "jobs" and h["op"] == "insert":
            c.execute("UPDATE jobs SET status='cancelled' WHERE id=?", (h["row_id"],))
        elif h["tbl"] == "jobs":
            c.execute("UPDATE jobs SET status=? WHERE id=?", (h["prev"], h["row_id"]))
            if h["prev"] == "open":
                c.execute("UPDATE jobs SET ready_at=NULL WHERE id=?", (h["row_id"],))
        elif h["tbl"] == "orders":
            c.execute("UPDATE orders SET status='cancelled' WHERE id=?", (h["row_id"],))
        c.execute("UPDATE history SET undone=1 WHERE id=?", (h["id"],))
        _action(c, shop_id, "undo", f"Undo: {h['label']}", status="info")
    return {"ok": True, "say": T(lang, "undo", label=h["label"])}


# ------------------------------------------------------------------ briefing + automations
def briefing(shop_id):
    """Morning plan: what's due, what's late, who owes, and one suggestion."""
    shop = get_shop(shop_id)
    lang = shop.get("lang") if shop.get("lang") in LANGS else "hi"
    t = now()
    when = lambda j: fmt_when(datetime.fromisoformat(j["due_at"]), lang=lang)
    jobs = list_jobs(shop_id)
    today = [j for j in jobs if j["due_at"] and datetime.fromisoformat(j["due_at"]).date() == t.date() and j["status"] == "open"]
    overdue = [j for j in jobs if j["overdue"]]
    ready = [j for j in jobs if j["status"] == "ready"]
    tomorrow_visits = [j for j in jobs if j["kind"] == "visit" and j["due_at"] and
                       datetime.fromisoformat(j["due_at"]).date() == (t + timedelta(days=1)).date()]
    dues = dues_list(shop_id)
    total = sum(d["balance"] for d in dues)
    lines = [T(lang, "hello_owner", greet=T(lang, "greet_am" if t.hour < 12 else "greet"), owner=shop["owner_name"])]
    # Short and spoken: only the two most important points (most urgent first), then one suggestion.
    # Totals, the Bharosa score and full lists are already on the dashboard (stat cards, pill, tabs).
    points = []
    if overdue:
        points.append(T(lang, "b_overdue", n=len(overdue), list=overdue[0]["title"]))
    if today:
        points.append(T(lang, "b_today", n=len(today), list=f"{today[0]['title']} ({when(today[0])})"))
    if ready:
        points.append(T(lang, "b_ready", n=len(ready), list=", ".join(j["customer"] for j in ready[:2])))
    if tomorrow_visits:
        points.append(T(lang, "b_visits", list=f"{tomorrow_visits[0]['customer']} {when(tomorrow_visits[0])}"))
    tomorrow_load = sum(1 for j in jobs if j["status"] == "open" and j["due_at"] and
                        datetime.fromisoformat(j["due_at"]).date() == (t + timedelta(days=1)).date())
    if tomorrow_load >= CAPACITY.get(shop["type"], 4):
        points.append(T(lang, "b_busy", n=tomorrow_load))
    if dues:
        points.append(T(lang, "b_dues", total=fmt_inr(total), name=dues[0]["name"], amt=fmt_inr(dues[0]["balance"])))
    lines += points[:2]
    trust = bharosa(shop_id)
    suggestion = _suggestion(shop, dues, jobs, lang)
    if suggestion:
        lines.append(suggestion["text"])
    if len(lines) == 1:
        lines.append(T(lang, "b_empty"))
    return {"ok": True, "text": " ".join(lines), "lines": lines, "suggestion": suggestion,
            "stats": {"today": len(today), "overdue": len(overdue), "ready": len(ready), "dues_total": total,
                      "dues_count": len(dues)}, "bharosa": trust}


def _suggestion(shop, dues, jobs, lang="hi"):
    pre = T(lang, "sug_prefix")
    old = [d for d in dues if d["days"] >= 7]
    if old:
        d = max(old, key=lambda x: x["balance"])
        return {"text": pre + T(lang, "sug_dues", name=d["name"], amt=fmt_inr(d["balance"]), days=d["days"]),
                "action": "send_reminder", "customer": d["name"]}
    with db() as c:
        if shop["type"] == "service":
            r = c.execute("""SELECT cu.name, j.item, MAX(j.updated_at) last FROM jobs j JOIN customers cu ON cu.id=j.customer_id
                             WHERE j.shop_id=? AND j.status='done' AND j.kind='job' GROUP BY cu.id ORDER BY last LIMIT 1""",
                          (shop["id"],)).fetchone()
            if r and (now() - datetime.fromisoformat(r["last"])).days >= 80:
                days = (now() - datetime.fromisoformat(r["last"])).days
                return {"text": pre + T(lang, "sug_service", name=r["name"], item=r["item"], days=days),
                        "action": "send_message", "customer": r["name"],
                        "message": T(lang, "sug_service_msg", name=r["name"], item=r["item"], shop=shop["name"])}
        r = c.execute("""SELECT cu.name, MAX(l.created_at) last FROM ledger l JOIN customers cu ON cu.id=l.customer_id
                         WHERE l.shop_id=? GROUP BY cu.id ORDER BY last LIMIT 1""", (shop["id"],)).fetchone()
        if r and (now() - datetime.fromisoformat(r["last"])).days >= 21:
            days = (now() - datetime.fromisoformat(r["last"])).days
            return {"text": pre + T(lang, "sug_absent", name=r["name"], days=days),
                    "action": "send_message", "customer": r["name"],
                    "message": T(lang, "sug_absent_msg", name=r["name"], shop=shop["name"])}
    return None


def run_automations():
    """Background follow-ups: late jobs and tomorrow's visits. Yaari acts without being asked."""
    t = now()
    with db() as c:
        shops = {r["id"]: (r["name"], r["lang"] if r["lang"] in LANGS else "hi") for r in c.execute("SELECT id,name,lang FROM shops")}
        late = c.execute("""SELECT j.*, cu.name cname, cu.phone FROM jobs j JOIN customers cu ON cu.id=j.customer_id
                            WHERE j.status='open' AND j.followed_up=0 AND j.due_at IS NOT NULL AND j.due_at < ?""",
                         (t.isoformat(),)).fetchall()
        for j in late:
            name, lang = shops[j["shop_id"]]
            thing = j["item"] or T(lang, "thing")
            msg = T(lang, "late_msg", name=j["cname"], thing=thing, shop=name)
            _action(c, j["shop_id"], "followup", T(lang, "late_title", title=j["title"]),
                    msg, {"name": j["cname"], "phone": j["phone"]})
            c.execute("UPDATE jobs SET followed_up=1 WHERE id=?", (j["id"],))
        soon = c.execute("""SELECT j.*, cu.name cname, cu.phone FROM jobs j JOIN customers cu ON cu.id=j.customer_id
                            WHERE j.status='open' AND j.kind='visit' AND j.reminded=0 AND j.due_at BETWEEN ? AND ?""",
                         (t.isoformat(), (t + timedelta(hours=30)).isoformat())).fetchall()
        for j in soon:
            name, lang = shops[j["shop_id"]]
            when = fmt_when(datetime.fromisoformat(j["due_at"]), lang=lang)
            msg = T(lang, "visit_msg", name=j["cname"], shop=name, when=when, title=j["title"])
            _action(c, j["shop_id"], "visit", T(lang, "visit_title", name=j["cname"], when=when), msg,
                    {"name": j["cname"], "phone": j["phone"]})
            c.execute("UPDATE jobs SET reminded=1 WHERE id=?", (j["id"],))
    return len(late) + len(soon)


def list_actions(shop_id, limit=40):
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM actions WHERE shop_id=? ORDER BY id DESC LIMIT ?", (shop_id, limit))]


def set_action_status(shop_id, action_id, status="done"):
    with db() as c:
        c.execute("UPDATE actions SET status=? WHERE id=? AND shop_id=?", (status, action_id, shop_id))


def snapshot(shop_id):
    """Everything the dashboard needs, plus the context block for the voice agent."""
    with db() as c:
        customers = [r["name"] for r in c.execute("SELECT name FROM customers WHERE shop_id=? AND kind='customer' ORDER BY name", (shop_id,))]
        suppliers = [dict(r) for r in c.execute("SELECT name, tags FROM customers WHERE shop_id=? AND kind='supplier'", (shop_id,))]
    return {"shop": get_shop(shop_id), "dues": dues_list(shop_id), "jobs": list_jobs(shop_id),
            "actions": list_actions(shop_id), "briefing": briefing(shop_id),
            "customers": customers, "suppliers": suppliers}


def public_shop(shop):
    return {k: shop.get(k) for k in ("id", "name", "type", "owner_name", "phone", "city", "lang")}


def dumps(x):
    return json.dumps(x, ensure_ascii=False, default=str)
