"""Spoken replies and WhatsApp drafts in the shop's language.

Each shop has a language: "hi" (Hinglish, the default) or "te" (Tenglish). Both are written in
English letters and mix in everyday English shop words, the way owners actually talk and type:
"Ravi ki bike ready hai" / "Ravi bike ready ayyindi".
"""
from .db import db

LANGS = ("hi", "te")

TEXT = {
    # ---- errors / clarifications
    "need_name": {"hi": "Customer ka naam nahi mila", "te": "Customer peru ardham kaaledu"},
    "not_found": {"hi": "{name} naam ka koi {what} nahi mila", "te": "{name} ane {what} evaru leru"},
    "w_customer": {"hi": "customer", "te": "customer"},
    "w_supplier": {"hi": "supplier", "te": "supplier"},
    "choice": {"hi": "Kaunse? {opts}?", "te": "Evaru? {opts}?"},
    "or": {"hi": " ya ", "te": " leda "},
    "amt_unclear": {"hi": "Amount samajh nahi aaya, dobara boliye", "te": "Amount ardham kaaledu, malli cheppandi"},
    "amt_zero": {"hi": "Amount zero se zyada hona chahiye", "te": "Amount zero kanna ekkuva undaali"},
    "reset_done": {"hi": "Demo data reset ho gaya", "te": "Demo data reset ayyindi"},

    # ---- khata
    "udhar_confirm": {"hi": "{amt} {name} ke khaate mein udhar. Pakka? Haan ya nahi boliye.",
                      "te": "{name} khaata lo {amt} baaki raayaalaa? Avunu leda vaddu cheppandi."},
    "new_cust": {"hi": "{name} naye customer hain, khaata khol diya. ", "te": "{name} kotha customer, khaata open chesaanu. "},
    "udhar_added": {"hi": "{name} ke khaate mein {amt} udhar jod diya. Ab total baaki {bal}.",
                    "te": "{name} khaata lo {amt} baaki raasaanu. Total baaki {bal}."},
    "paid": {"hi": "{name} se {amt} jama kiya. {tail}", "te": "{name} nundi {amt} jama chesaanu. {tail}"},
    "paid_left": {"hi": "Ab baaki {bal}.", "te": "Inka baaki {bal}."},
    "paid_clear": {"hi": "Poora hisaab clear!", "te": "Lekka motham clear!"},
    "paid_adv": {"hi": "{amt} advance hai.", "te": "{amt} advance undi."},
    "opening": {"hi": "{name} ka purana baaki {amt} likh liya.", "te": "{name} paata baaki {amt} raasaanu."},
    "last_pay_days": {"hi": " Aakhri payment {days} din pehle.", "te": " Last payment {days} rojula kritham."},
    "last_pay_today": {"hi": " Aaj hi payment aayi thi.", "te": " Ivaale payment vachindi."},
    "bal": {"hi": "{name} ka {bal} baaki hai.{extra}", "te": "{name} baaki {bal}.{extra}"},
    "bal_zero": {"hi": "{name} ka koi baaki nahi hai.", "te": "{name} ki em baaki ledu."},
    "dues_none": {"hi": "Kisi ka koi baaki nahi hai. Badhiya!", "te": "Evariki baaki ledu. Super!"},
    "dues": {"hi": "Kul {total} baaki hai. {top}{more}. Kisi ko reminder bhejun?",
             "te": "Total baaki {total}. {top}{more}. Evarikaina reminder pampanaa?"},
    "and_more": {"hi": " aur {n} log", "te": " inka {n} mandi"},
    "remind_not_needed": {"hi": "{name} ka koi baaki nahi hai, reminder ki zarurat nahi.",
                          "te": "{name} ki baaki ledu, reminder avasaram ledu."},
    "remind_msg": {"hi": "Namaste {name}, {sign} mein aapka {bal} baaki hai. Suvidha anusaar jama kar dijiye. Dhanyavaad!",
                   "te": "Namaste {name}, {sign} lo mee baaki {bal} undi. Veelainappudu kattandi. Dhanyavaadaalu!"},
    "remind_title": {"hi": "Payment reminder: {name} ({bal})", "te": "Payment reminder: {name} ({bal})"},
    "nobody_due": {"hi": "Kisi ka baaki nahi hai.", "te": "Evariki baaki ledu."},
    "remind_ready": {"hi": "{names} ko WhatsApp reminder taiyaar hai. Actions mein bhejiye.",
                     "te": "{names} ki WhatsApp reminder ready. Actions lo pampandi."},

    # ---- jobs / visits
    "lbl_job": {"hi": "Job card ban gaya", "te": "Job card ready"},
    "lbl_visit": {"hi": "Visit book ho gayi", "te": "Visit book ayyindi"},
    "lbl_delivery": {"hi": "Delivery note ho gayi", "te": "Delivery note chesaanu"},
    "by_when": {"hi": ", {when} tak", "te": ", {when} lopu"},
    "adv": {"hi": ", {amt} advance", "te": ", {amt} advance"},
    "ask_when": {"hi": " Kab tak ka promise hai?", "te": " Eppatiki ready cheyyaali?"},
    "no_open_job": {"hi": "{name} ka koi khula kaam nahi mila", "te": "{name} ki pending pani edi ledu"},
    "bad_status": {"hi": "Status ready, done ya cancelled hona chahiye", "te": "Status ready, done leda cancelled undaali"},
    "st_ready": {"hi": "{title} ready mark kiya.", "te": "{title} ready ani mark chesaanu."},
    "st_done": {"hi": "{title} deliver ho gaya, job band.", "te": "{title} delivery ayyindi, job close."},
    "st_cancelled": {"hi": "{title} cancel kar diya.", "te": "{title} cancel chesaanu."},
    "bill": {"hi": " Bill {amt}", "te": " Bill {amt}"},
    "bill_adv": {"hi": ", {adv} advance mila, {due} dena hai.", "te": ", {adv} advance ichaaru, inka {due} ivvaali."},
    "thing": {"hi": "kaam", "te": "pani"},
    "ready_msg": {"hi": "Namaste {name}, aapka {thing} ready hai.{bill} Aap kabhi bhi le ja sakte hain. - {sign}",
                  "te": "Namaste {name}, mee {thing} ready ayyindi.{bill} Eppudaina vachi teesukellachu. - {sign}"},
    "ready_title": {"hi": "{name} ko 'ready' message", "te": "{name} ki 'ready' message"},
    "ready_wa": {"hi": " {name} ko WhatsApp message taiyaar hai.", "te": " {name} ki WhatsApp message ready."},
    "no_time": {"hi": "time nahi bataya", "te": "time cheppaledu"},

    # ---- overpromise alarm + Bharosa score
    "overload": {"hi": "Ruko! {day} pehle se {n} kaam ka promise hai{late}. Phir bhi {day} likhun, ya {alt} kar dun? Haan boliye, ya naya din.",
                 "te": "Aagandi! {day} already {n} panulu promise chesaaru{late}. Ayina {day} raayana, leda {alt} maarchana? Avunu leda kotha roju cheppandi."},
    "overload_late": {"hi": ", aur pichle 30 din mein {late} promise late hue", "te": ", last 30 rojullo {late} promises late ayyayi"},
    "overload_noalt": {"hi": "koi aur din", "te": "vere roju"},
    "bharosa": {"hi": "Bharosa score: pichle 30 din mein {total} mein se {kept} promise time pe poore hue, yaani {pct}%.",
                "te": "Bharosa score: last 30 rojullo {kept}/{total} promises time ki ayyayi, ante {pct}%."},
    "bharosa_none": {"hi": "Bharosa score ke liye abhi promises kam hain. Thode din mein dikhega.",
                     "te": "Bharosa score ki inka promises takkuva unnayi. Konni rojullo kanipistundi."},
    "b_bharosa": {"hi": "Bharosa score {pct}% ({kept}/{total} promise time pe).", "te": "Bharosa score {pct}% ({kept}/{total} promises time ki)."},
    "b_busy": {"hi": "Kal pehle se {n} promise hain, naya promise soch-samajh ke dijiye.",
               "te": "Repu already {n} promises unnayi, kotha promise jaagrattaga ivvandi."},

    # ---- suppliers / messages
    "no_supplier": {"hi": "Koi supplier save nahi hai", "te": "Supplier evaru save kaaledu"},
    "which_supplier": {"hi": "'{items}' ke liye kaunsa supplier? Naam boliye: {names}",
                       "te": "'{items}' ki ye supplier? Peru cheppandi: {names}"},
    "order_msg": {"hi": "Namaste {sup}, {sign} se order: {items}. Kab tak bhej denge? Dhanyavaad.",
                  "te": "Namaste {sup}, {sign} nundi order: {items}. Eppatiki pampagalaru? Dhanyavaadaalu."},
    "order_title": {"hi": "Supplier order: {sup} — {items}", "te": "Supplier order: {sup} — {items}"},
    "order_say": {"hi": "{sup} ko order taiyaar: {items}. Actions mein ek tap se bhejiye.",
                  "te": "{sup} ki order ready: {items}. Actions lo okka tap tho pampandi."},
    "msg_title": {"hi": "Message: {name}", "te": "Message: {name}"},
    "msg_ready": {"hi": "{name} ke liye message taiyaar hai.", "te": "{name} kosam message ready."},

    # ---- undo / history labels
    "undo_none": {"hi": "Hatane ke liye koi entry nahi hai.", "te": "Teeseyadaaniki entry edi ledu."},
    "undo": {"hi": "Theek hai, hata diya: {label}.", "te": "Sare, teesesaanu: {label}."},
    "h_udhar": {"hi": "{name} udhar {amt}", "te": "{name} baaki {amt}"},
    "h_paid": {"hi": "{name} jama {amt}", "te": "{name} jama {amt}"},
    "h_opening": {"hi": "{name} purana baaki {amt}", "te": "{name} paata baaki {amt}"},
    "h_order": {"hi": "{sup} order: {items}", "te": "{sup} order: {items}"},

    # ---- briefing
    "greet_am": {"hi": "Suprabhat", "te": "Subhodayam"},
    "greet": {"hi": "Namaste", "te": "Namaste"},
    "hello_owner": {"hi": "{greet} {owner} ji!", "te": "{greet} {owner} garu!"},
    "b_today": {"hi": "Aaj {n} kaam ka promise hai: {list}.", "te": "Ivaala ivvaalsina panulu {n}: {list}."},
    "b_overdue": {"hi": "{n} kaam late hai: {list}. Customer ko update de dijiye.",
                  "te": "Late ayina panulu {n}: {list}. Customer ki update ivvandi."},
    "b_ready": {"hi": "{n} kaam ready hai par customer le nahi gaye: {list}.",
                "te": "Ready ayina teesukellanivi {n}: {list}."},
    "b_visits": {"hi": "Kal visit: {list}.", "te": "Repu visit: {list}."},
    "b_dues": {"hi": "Kul udhar {total} baaki, sabse zyada {name} ka {amt}.",
               "te": "Total baaki {total}, andarikante ekkuva {name}: {amt}."},
    "b_empty": {"hi": "Aaj koi pending kaam nahi. Bolkar naya kaam ya udhar likhwaiye.",
                "te": "Ivaala pending pani edi ledu. Cheppandi, kotha pani leda baaki raastaanu."},
    "sug_prefix": {"hi": "Sujhav: ", "te": "Suchana: "},
    "sug_dues": {"hi": "{name} ka {amt} {days} din se baaki hai. Reminder bhejun?",
                 "te": "{name} baaki {amt}, {days} rojuluga undi. Reminder pampanaa?"},
    "sug_service": {"hi": "{name} ki {item} ki service {days} din pehle hui thi, service due hai. Message bhejun?",
                    "te": "{name} {item} service {days} rojula kritham jarigindi, malli service time ayyindi. Message pampanaa?"},
    "sug_service_msg": {"hi": "Namaste {name}, aapki {item} ki service due hai. Is hafte le aaiye, 10% chhoot milegi. - {shop}",
                        "te": "Namaste {name}, mee {item} service time ayyindi. Ee vaaram teesukuraandi, 10% discount undi. - {shop}"},
    "sug_absent": {"hi": "{name} {days} din se dukaan nahi aaye. Unhe ek offer bhejun?",
                   "te": "{name} {days} rojuluga shop ki raaledu. Oka offer pampanaa?"},
    "sug_absent_msg": {"hi": "Namaste {name}, bahut din ho gaye! Is hafte {shop} par aapke liye khaas offer hai.",
                       "te": "Namaste {name}, chaala rojulaindi! Ee vaaram {shop} lo mee kosam special offer undi."},

    # ---- automations
    "late_msg": {"hi": "Namaste {name}, aapke {thing} mein thoda aur samay lag raha hai. Ready hote hi hum turant batayenge. Maafi chahte hain. - {shop}",
                 "te": "Namaste {name}, mee {thing} ki inkonchem time padutundi. Ready avvagaane ventane cheptaam. Sorry. - {shop}"},
    "late_title": {"hi": "Late: {title} — customer ko update bhejiye", "te": "Late: {title} — customer ki update pampandi"},
    "visit_msg": {"hi": "Namaste {name}, {shop} se {when} aapke ghar visit pakka hai ({title}). Koi badlav ho to batayein.",
                  "te": "Namaste {name}, {shop} nundi {when} mee intiki visit confirm ({title}). Emaina maarpu unte cheppandi."},
    "visit_title": {"hi": "Visit confirm: {name} ({when})", "te": "Visit confirm: {name} ({when})"},

    # ---- offline engine
    "e_empty": {"hi": "Haan ji, boliye.", "te": "Cheppandi."},
    "e_bye": {"hi": "Theek hai! Zarurat ho to Suno Yaari boliye.", "te": "Sare! Avasaram aithe Suno Yaari anandi."},
    "e_cancel": {"hi": "Theek hai, kuch nahi kiya.", "te": "Sare, emi cheyyaledu."},
    "e_help": {"hi": "Aise boliye: 'Sharma ji ka 450 udhar likho', 'Gupta ji ne 500 diye', 'Ravi ki bike ka brake pad, kal shaam tak ready', "
                     "'Kiska kitna baaki hai', 'Rice khatam, order karo', 'Aaj ka plan', ya 'Galat ho gaya, hatao'.",
               "te": "Ila cheppandi: 'Ravi bike brake pad maarchaali, repu saayantram lopu ready', 'Anita Activa ready ayyindi', "
                     "'Deepak 600 ichaadu', 'Evariki entha baaki', 'Ivaala plan', leda 'Tappu, teeseyi'."},
    "e_unknown": {"hi": "Maaf kijiye, samajh nahi aaya. ", "te": "Sorry, ardham kaaledu. "},
    "e_opening_help": {"hi": "Naam aur amount saath boliye, jaise: 'Purana hisaab, Sharma ji 1200, Gupta ji 500'.",
                       "te": "Peru, amount kalipi cheppandi, udaa: 'Paata baaki, Ravi 1200, Deepak 500'."},
    "e_opening": {"hi": "Purana hisaab: {n} logon ka kul {total} likh liya. ", "te": "Paata baaki: {n} mandi total {total} raasaanu. "},
}


def t(lang: str, key: str, **kw) -> str:
    entry = TEXT[key]
    return entry.get(lang if lang in LANGS else "hi", entry["hi"]).format(**kw)


def shop_lang(shop_id) -> str:
    with db() as c:
        row = c.execute("SELECT lang FROM shops WHERE id=?", (shop_id,)).fetchone()
    return (row["lang"] if row and row["lang"] in LANGS else "hi")
