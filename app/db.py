"""SQLite storage + demo seed data (two shops: kirana and service)."""
import hashlib
import os
import sqlite3
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from .textutil import now

DB_PATH = os.getenv("YAARI_DB", str(Path(__file__).resolve().parent.parent / "data" / "yaari.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS shops (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL,      -- kirana | service
  owner_name TEXT, phone TEXT UNIQUE, pin_hash TEXT, city TEXT,
  lang TEXT DEFAULT 'hi'                                                -- hi (Hindi/Hinglish) | te (Telugu)
);
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY, shop_id INTEGER NOT NULL, created_at TEXT
);
CREATE TABLE IF NOT EXISTS customers (
  id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, name TEXT NOT NULL, phone TEXT,
  kind TEXT DEFAULT 'customer',                                         -- customer | supplier
  tags TEXT DEFAULT '',                                                 -- supplier items / vehicle etc
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS ledger (
  id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, customer_id INTEGER NOT NULL,
  kind TEXT NOT NULL,                                                   -- udhar | payment | opening
  amount INTEGER NOT NULL, note TEXT DEFAULT '', created_at TEXT, undone INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS jobs (                                       -- every spoken promise with a deadline
  id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, customer_id INTEGER NOT NULL,
  kind TEXT DEFAULT 'job',                                              -- job | visit | delivery
  title TEXT NOT NULL, item TEXT DEFAULT '', amount INTEGER DEFAULT 0, advance INTEGER DEFAULT 0,
  due_at TEXT, status TEXT DEFAULT 'open',                              -- open | ready | done | cancelled
  created_at TEXT, updated_at TEXT, followed_up INTEGER DEFAULT 0, reminded INTEGER DEFAULT 0,
  ready_at TEXT                                                         -- when the promise was actually met (Bharosa score)
);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, supplier_id INTEGER NOT NULL,
  items TEXT NOT NULL, status TEXT DEFAULT 'sent', created_at TEXT
);
CREATE TABLE IF NOT EXISTS actions (                                    -- what Yaari did / outbox
  id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, kind TEXT NOT NULL,
  title TEXT NOT NULL, message TEXT DEFAULT '', to_name TEXT DEFAULT '', wa_link TEXT DEFAULT '',
  status TEXT DEFAULT 'pending',                                        -- pending | done | info
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS history (                                    -- for voice undo
  id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, tbl TEXT, row_id INTEGER, op TEXT,
  prev TEXT, label TEXT, created_at TEXT, undone INTEGER DEFAULT 0
);
"""


def hash_pin(pin: str) -> str:
    return hashlib.sha256(f"yaari::{pin}".encode()).hexdigest()


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.executescript(SCHEMA)
        if "lang" not in {r["name"] for r in c.execute("PRAGMA table_info(shops)")}:   # databases from before Telugu
            c.execute("ALTER TABLE shops ADD COLUMN lang TEXT DEFAULT 'hi'")
        if "ready_at" not in {r["name"] for r in c.execute("PRAGMA table_info(jobs)")}:
            c.execute("ALTER TABLE jobs ADD COLUMN ready_at TEXT")
        if not c.execute("SELECT 1 FROM shops LIMIT 1").fetchone():
            seed(c)


DEMO_SHOPS = {
    "kirana": dict(name="Annapurna Kirana Store", owner_name="Ramesh", phone="9000000001", city="Hyderabad"),
    "service": dict(name="Balaji Auto & AC Care", owner_name="Suresh", phone="9000000002", city="Pune"),
}


def seed(c, only_type: str | None = None, lang: str = "hi"):
    """Demo data. Job titles and notes are written the way that shop's owner would say them:
    Hinglish ("Anita ki Activa service") or Tenglish ("Anita Activa service")."""
    L = lambda hi, te: te if lang == "te" else hi
    t = now().replace(minute=0, second=0)
    ago = lambda **kw: (t - timedelta(**kw)).isoformat()
    ahead = lambda **kw: (t + timedelta(**kw)).isoformat()

    def shop(kind):
        info = DEMO_SHOPS[kind]
        row = c.execute("SELECT id FROM shops WHERE phone=?", (info["phone"],)).fetchone()
        if row:
            sid = row["id"]
            for tbl in ("customers", "ledger", "jobs", "orders", "actions", "history"):
                c.execute(f"DELETE FROM {tbl} WHERE shop_id=?", (sid,))
            return sid
        cur = c.execute("INSERT INTO shops(name,type,owner_name,phone,pin_hash,city) VALUES (?,?,?,?,?,?)",
                        (info["name"], kind, info["owner_name"], info["phone"], hash_pin("1234"), info["city"]))
        return cur.lastrowid

    def cust(sid, name, phone, kind="customer", tags="", created=None):
        return c.execute("INSERT INTO customers(shop_id,name,phone,kind,tags,created_at) VALUES (?,?,?,?,?,?)",
                         (sid, name, phone, kind, tags, created or ago(days=60))).lastrowid

    def led(sid, cid, kind, amt, when, note=""):
        c.execute("INSERT INTO ledger(shop_id,customer_id,kind,amount,note,created_at) VALUES (?,?,?,?,?,?)",
                  (sid, cid, kind, amt, note, when))

    def job(sid, cid, title, item, due, status="open", kind="job", amount=0, advance=0, created=None, ready=None):
        c.execute("""INSERT INTO jobs(shop_id,customer_id,kind,title,item,amount,advance,due_at,status,created_at,updated_at,ready_at)
                     VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (sid, cid, kind, title, item, amount, advance, due, status, created or ago(days=1),
                   ready or created or ago(days=1), ready))

    def history(sid, cids, kind, item, on_time, late):
        """Past promises for the Bharosa score: `on_time` met before the deadline, `late` met after it."""
        for i in range(on_time + late):
            due = t - timedelta(days=2 + i * 2, hours=-18)
            met = due - timedelta(hours=2) if i >= late else due + timedelta(hours=20)
            job(sid, cids[i % len(cids)], item, item, due.isoformat(), status="done",
                kind=kind, created=(due - timedelta(days=1)).isoformat(), ready=met.isoformat())

    if only_type in (None, "kirana"):
        k = shop("kirana")
        sharma = cust(k, "Sharma ji", "9876500001")
        gupta = cust(k, "Gupta ji", "9876500002")
        meena = cust(k, "Meena didi", "9876500003")
        iqbal = cust(k, "Iqbal bhai", "9876500004")
        pooja = cust(k, "Pooja", "9876500005")
        cust(k, "Agarwal Traders", "9876500010", "supplier", "rice,chawal,chaval,atta,ata,dal,cheeni,chini,sugar,oil,tel,bags")
        cust(k, "Verma Dairy", "9876500011", "supplier", "doodh,milk,dahi,paneer,butter,ghee")
        led(k, sharma, "udhar", 700, ago(days=12), "mahine ka ration")
        led(k, sharma, "udhar", 500, ago(days=6), "tel aur cheeni")
        led(k, gupta, "udhar", 900, ago(days=9))
        led(k, gupta, "payment", 400, ago(days=3))
        led(k, meena, "udhar", 850, ago(days=4))
        led(k, iqbal, "udhar", 300, ago(days=40))
        led(k, iqbal, "payment", 300, ago(days=35))
        led(k, pooja, "udhar", 300, ago(days=2))
        job(k, meena, "Meena didi ka monthly ration home delivery", "ration", ahead(hours=5), kind="delivery")
        job(k, sharma, "Sharma ji ke liye Fortune oil ka 5 litre dabba mangwana", "oil", ahead(days=1))
        history(k, [sharma, gupta, meena, pooja], "delivery", "Ration home delivery", on_time=9, late=1)

    if only_type in (None, "service"):
        s = shop("service")
        ravi = cust(s, "Ravi", "9876500021", tags="Hero Splendor")
        kumar = cust(s, "Kumar sir", "9876500022", tags="Voltas AC")
        anita = cust(s, "Anita", "9876500023", tags="Honda Activa")
        deepak = cust(s, "Deepak", "9876500024", tags="Bajaj Pulsar")
        cust(s, "Shree Auto Parts", "9876500030", "supplier",
             "brake,pad,brake pad,oil,engine oil,chain,spark,plug,clutch,tyre,battery,parts")
        cust(s, "CoolTech AC Spares", "9876500031", "supplier", "gas,ac gas,compressor,capacitor,filter,copper")
        job(s, ravi, L("Ravi ki Splendor full service", "Ravi Splendor full service"), "Splendor", ago(days=95), status="done",
            amount=650, created=ago(days=96))
        job(s, anita, L("Anita ki Activa service + brake shoe change", "Anita Activa service + brake shoe change"), "Activa",
            ago(hours=20), amount=900, advance=300)
        job(s, deepak, L("Deepak ki Pulsar clutch plate change", "Deepak Pulsar clutch plate change"), "Pulsar", ago(hours=3),
            status="ready", amount=1400, advance=500, ready=ago(hours=4))
        job(s, kumar, L("Kumar sir ke ghar AC gas refill + service", "Kumar sir intiki AC gas refill + service"), "AC",
            ahead(days=1, hours=1), kind="visit", amount=1800)
        led(s, deepak, "udhar", 600, ago(days=15), L("pichli service ka baaki", "paata service baaki"))
        led(s, anita, "udhar", 400, ago(days=8))
        # Bharosa score history (13 of 14 on time) and a busy tomorrow evening, so the overpromise alarm has something to say
        imran = cust(s, "Imran", "9876500025", tags="Bajaj Pulsar")
        lakshmi = cust(s, "Lakshmi", "9876500026", tags="TVS Jupiter")
        venkat = cust(s, "Venkat", "9876500027", tags="Hero Glamour")
        history(s, [imran, lakshmi, venkat], "job", "Bike service", on_time=13, late=1)
        kal_shaam = (t + timedelta(days=1)).replace(hour=18)
        job(s, imran, L("Imran ki Pulsar chain sprocket change", "Imran Pulsar chain sprocket change"), "Pulsar",
            kal_shaam.isoformat(), amount=1600, advance=500)
        job(s, lakshmi, L("Lakshmi ki Jupiter full service", "Lakshmi Jupiter full service"), "Jupiter",
            (kal_shaam - timedelta(hours=1)).isoformat(), amount=700)
        job(s, venkat, L("Venkat ki Glamour self-start repair", "Venkat Glamour self-start repair"), "Glamour",
            (kal_shaam + timedelta(hours=1)).isoformat(), amount=950, advance=300)
