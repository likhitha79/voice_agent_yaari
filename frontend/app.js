/* Yaari dashboard + voice wiring */
const $ = (s) => document.querySelector(s);
const state = { token: null, config: null, data: null, voice: null, liveUser: null, liveYaari: null };
try { state.token = localStorage.getItem("yaari_token"); } catch (e) {}

const EXAMPLES = {
  kirana: [
    "Sharma ji ne 450 ka saamaan udhaar liya", "Gupta ji ne 500 diye", "Kiska kitna paisa baaki hai?",
    "Rice bags khatam, supplier ko order karo", "Pooja ka paanch hazaar udhaar", "Galat ho gaya, hatao",
    "Purana hisaab: Kamla ji 1200, Raju 500", "Aaj ka plan batao",
  ],
  service: [
    "Ravi ki bike ka brake pad badalna hai, kal shaam tak ready, 800 lagenge", "Saturday 11 baje Kumar sir ke ghar AC service",
    "Anita ki Activa ready hai", "Deepak le gaya gaadi", "Deepak ne 600 diye", "Kiska kitna baaki hai?",
    "Brake pad 10 piece order karo", "Aaj kya pending hai?", "Bharosa score kitna hai?",
  ],
  service_te: [
    "Ravi bike brake pad maarchaali, repu saayantram lopu ready, 800 avutundi", "Sanivaaram 11 gantalaku Kumar sir intiki AC service",
    "Anita Activa ready ayyindi", "Deepak bandi teesukellaadu", "Deepak 600 ichaadu", "Evariki entha baaki?",
    "Brake pad 10 aipoyaayi, order pettu", "Ivaala plan cheppu", "Bharosa score entha?", "Tappu, teeseyi",
  ],
};
/* a few UI lines that the owner hears or reads while talking, in the shop's language */
const UI = {
  hi: { idle: "Tap karke Yaari ko on karein", connecting: "Jod rahe hain…", listening: "Sun raha hoon… (khatam karne ke liye \"Bas Yaari\")",
        speaking: "Yaari bol raha hai (beech mein bol sakte hain)", thinking: "Samajh raha hoon…",
        sleeping: "💤 \"Suno Yaari\" boliye. Tab tak kuch record nahi hota.", placeholder: "Ya yahan likhiye… e.g. Sharma ji ka 450 udhaar",
        plan: "Aaj ka plan batao", yes: "Haan, karo", sug: /^Sujhav:\s*/,
        talkH: "Yaari se baat karein", planH: "☀️ Aaj ka plan", planBtn: "▶ Plan sunaao", send: "Bhejo", tryH: "Try saying",
        hf: 'Hands-free: <b>"Suno Yaari"</b> se shuru · <b>"Bas Yaari"</b> se band',
        hint: "Boliye jaise dukaan mein bolte hain. Yaari likh lega, yaad rakhega aur follow-up karega.",
        tabs: { promises: "Promises", khata: "Khata", actions: "Yaari ne kiya" },
        stats: { today: "Aaj ke promises", overdue: "Late kaam", ready: "Ready, pickup baaki" }, dues: (n) => `Udhaar (${n} log)`,
        total: "Kul baaki", days: (n) => `${n} din se`, today: "aaj", noNum: "number nahi", wa: "WhatsApp bhejo", done: "Ho gaya",
        bharosaTip: (k, t) => `Pichle 30 din mein ${t} mein se ${k} promise time pe poore hue`,
        overload: "⚠ Overpromise alarm: yeh din pehle se full hai", confirm: "⚠ Confirmation chahiye", choice: "? Kaun sa customer" },
  te: { idle: "Tap chesi Yaari ni on cheyyandi", connecting: "Connect avutondi…", listening: "Vintunnaanu… (aapadaniki \"Bas Yaari\")",
        speaking: "Yaari maatladutondi (madhyalo maatladavachu)", thinking: "Ardham chesukuntunnaanu…",
        sleeping: "💤 \"Suno Yaari\" anandi. Appati varaku emi record avvadu.", placeholder: "Leda ikkada raayandi… e.g. Deepak 600 ichaadu",
        plan: "Ivaala plan cheppu", yes: "Avunu, cheyyi", sug: /^Suchana:\s*/,
        talkH: "Yaari tho maatladandi", planH: "☀️ Ivaala plan", planBtn: "▶ Plan vinandi", send: "Pampu", tryH: "Ila cheppi chudandi",
        hf: 'Hands-free: <b>"Suno Yaari"</b> tho start · <b>"Bas Yaari"</b> tho stop',
        hint: "Shop lo maatladinatte cheppandi. Yaari raasukuntundi, gurtupettukuntundi, follow-up chestundi.",
        tabs: { promises: "Panulu", khata: "Khaata", actions: "Yaari chesinavi" },
        stats: { today: "Ivaala panulu", overdue: "Late panulu", ready: "Ready, teesukellaali" }, dues: (n) => `Baaki (${n} mandi)`,
        total: "Total baaki", days: (n) => `${n} rojuluga`, today: "ivaala", noNum: "number ledu", wa: "WhatsApp pampu", done: "Ayyindi",
        bharosaTip: (k, t) => `Last 30 rojullo ${t} lo ${k} promises time ki ayyayi`,
        overload: "⚠ Overpromise alarm: ee roju already full", confirm: "⚠ Confirmation kaavali", choice: "? Ye customer" },
};
const ui = () => UI[(state.data && state.data.shop.lang) || "hi"] || UI.hi;
const ICON = { reminder: "💰", message: "💬", order: "📦", followup: "⏰", visit: "🏠", undo: "↩️" };
const inr = (n) => "₹" + Number(n || 0).toLocaleString("en-IN");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(path, opts = {}) {
  const res = await fetch(path, {
    ...opts,
    headers: { "Content-Type": "application/json", ...(state.token ? { Authorization: "Bearer " + state.token } : {}) },
  });
  if (res.status === 401 && path !== "/api/login") { logout(); throw new Error("Session expired, login again"); }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || "Request failed");
  return body;
}

function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add("hidden"), 2600);
}

/* ---------------- auth ---------------- */
async function setToken(token) {
  state.token = token;
  try { localStorage.setItem("yaari_token", token); } catch (e) {}
  await enterApp();
}
function logout() {
  if (state.voice) state.voice.stop();
  state.token = null; state.voice = null;
  try { localStorage.removeItem("yaari_token"); } catch (e) {}
  $("#app").classList.add("hidden"); $("#login").classList.remove("hidden"); $("#chat").innerHTML = "";
  FX.meter("idle"); FX.hero(true);
}
document.querySelectorAll("[data-demo]").forEach((b) =>
  b.addEventListener("click", async () => {
    try { setToken((await api("/api/demo-login/" + b.dataset.demo, { method: "POST" })).token); }
    catch (e) { $("#loginError").textContent = e.message; }
  }));
$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = Object.fromEntries(new FormData(e.target));
  try { setToken((await api("/api/login", { method: "POST", body: JSON.stringify(f) })).token); }
  catch (err) { $("#loginError").textContent = err.message; }
});
$("#registerForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = Object.fromEntries(new FormData(e.target));
  $("#regError").textContent = "";
  try { setToken((await api("/api/register", { method: "POST", body: JSON.stringify(f) })).token); }
  catch (err) { $("#regError").textContent = err.message; }
});

/* Register card. Before the owner starts filling the form it cycles through shops already on Yaari
   (from /api/shops/wall: name, type, city only). Once they type or speak, it becomes their own card,
   numbered with the shop number they will get. The string + card hang as one pendulum: it sways when
   idle, can be grabbed and flung, and gets a nudge on every change. */
(function regCard() {
  const form = $("#registerForm"), card = $("#regCard"), rig = $("#regRig"), wrap = rig.parentElement;
  const TYPE = { kirana: ["🛒", "Kirana / general"], service: ["🔧", "Repair / service"] };
  const pad = (n) => "#" + String(n).padStart(4, "0");
  let wall = null, idx = 0, touched = false, pickedOption = false;

  function paint() {
    const f = Object.fromEntries(new FormData(form));
    touched = !!(f.name.trim() || f.owner_name.trim() || f.phone.trim() || pickedOption);
    const shop = !touched && wall && wall.recent.length ? wall.recent[idx % wall.recent.length] : null;
    card.classList.toggle("theirs", !!shop);
    if (shop) {
      $("#rcLabel").textContent = "Pehle se Yaari pe";
      $("#rcNo").textContent = pad(shop.no);
      $("#rcName").textContent = shop.name;
      $("#rcOwner").textContent = shop.city ? "📍 " + shop.city : "Yaari se judi dukaan";
      [$("#rcEmoji").textContent, $("#rcType").textContent] = TYPE[shop.type] || TYPE.kirana;
      $("#rcLang").textContent = shop.lang === "te" ? "Tenglish" : "Hinglish";
    } else {
      $("#rcLabel").textContent = "Aapka card";
      $("#rcNo").textContent = wall ? pad(wall.next_no) : "#····";
      $("#rcName").textContent = f.name.trim() || "Aapki Dukaan";
      $("#rcOwner").textContent = "Malik: " + (f.owner_name.trim() || "aapka naam");
      [$("#rcEmoji").textContent, $("#rcType").textContent] = TYPE[f.type] || TYPE.kirana;
      $("#rcLang").textContent = f.lang === "te" ? "Tenglish" : "Hinglish";
    }
    $("#rcCaption").innerHTML = wall
      ? `<b>${wall.count}</b> ${wall.count === 1 ? "dukaan" : "dukaanein"} pehle se Yaari pe · aapki dukaan hogi <b>${pad(wall.next_no)}</b>`
      : "";
  }
  form.addEventListener("input", () => { paint(); nudge(); });
  form.addEventListener("change", (e) => { if (e.target.type === "radio") pickedOption = true; paint(); nudge(); });

  async function loadWall() {
    try { wall = await (await fetch("/api/shops/wall")).json(); } catch (e) { wall = null; }
    paint();
  }
  loadWall();
  setInterval(() => { if (!touched && wall && wall.recent.length > 1 && !dragging) { idx++; paint(); nudge(1.6); } }, 3400);

  /* ---- pendulum ---- */
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let angle = 0, vel = 0, dragging = false, lastT = 0, visible = true;
  function nudge(f = 1) { if (!still && !dragging) vel += (Math.random() < .5 ? -1 : 1) * 0.45 * f; }   // ~3° per keystroke, ~5° per card change
  function pivot() { const r = wrap.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top }; }
  function step(t) {
    const dt = Math.min(2.5, lastT ? (t - lastT) / 16.7 : 1); lastT = t;
    if (!dragging) {
      const rest = Math.sin(t / 900) * 1.4;                       // gentle idle sway
      vel += (-0.018 * (angle - rest) - 0.045 * vel) * dt;
      angle += vel * dt;
    }
    rig.style.transform = `rotate(${angle.toFixed(2)}deg)`;
    card.style.transform = `perspective(700px) rotateY(${(-vel * 2.2).toFixed(2)}deg)`;  // a little twist while it moves
    if (visible) requestAnimationFrame(step);
  }
  if (!still) {
    new IntersectionObserver(([e]) => { const was = visible; visible = e.isIntersecting; if (visible && !was) { lastT = 0; requestAnimationFrame(step); } })
      .observe(wrap);
    requestAnimationFrame(step);
    rig.addEventListener("pointerdown", (e) => {
      if (e.target.closest("input,button")) return;
      dragging = true; rig.setPointerCapture(e.pointerId); rig.classList.add("grab");
    });
    rig.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      const p = pivot();
      // CSS rotate(+θ) swings the bottom of a hanging card to the left, so a pointer on the right means −θ
      const a = Math.max(-40, Math.min(40, Math.atan2(p.x - e.clientX, Math.max(20, e.clientY - p.y)) * 180 / Math.PI));
      vel = a - angle; angle = a;
    });
    const drop = () => { if (!dragging) return; dragging = false; rig.classList.remove("grab"); vel = Math.max(-6, Math.min(6, vel)); };
    rig.addEventListener("pointerup", drop);
    rig.addEventListener("pointercancel", drop);
  }

  /* "Bolo" buttons: one-shot browser speech recognition. Names are heard in en-IN so they come back
     in English letters (hi-IN would return Devanagari, te-IN Telugu script). */
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  document.querySelectorAll(".say-it").forEach((btn) => {
    if (!SR) { btn.remove(); return; }
    btn.addEventListener("click", () => {
      const input = form.elements[btn.dataset.say];
      const rec = new SR();
      rec.lang = "en-IN"; rec.interimResults = true; rec.maxAlternatives = 1;
      btn.classList.add("on"); btn.textContent = "● Sun raha…"; card.classList.add("listening");
      rec.onresult = (ev) => {
        const text = Array.from(ev.results).map((r) => r[0].transcript).join(" ").trim();
        input.value = text.replace(/\b\w/g, (c) => c.toUpperCase()).slice(0, Number(input.maxLength) || 40);
        paint();
      };
      const done = () => { btn.classList.remove("on"); btn.textContent = "🎙 Bolo"; card.classList.remove("listening"); };
      rec.onend = done;
      rec.onerror = (ev) => { done(); $("#regError").textContent = ev.error === "not-allowed" ? "Mic ki permission chahiye" : ""; };
      try { rec.start(); } catch (e) { done(); }
    });
  });
})();
$("#logoutBtn").addEventListener("click", logout);
$("#resetBtn").addEventListener("click", async () => {
  if (state.voice) state.voice.stop();
  const r = await api("/api/reset-demo", { method: "POST" }).catch((e) => ({ say: e.message }));
  $("#chat").innerHTML = ""; toast(r.say);
  FX.resetSeen(); state.prevDues = state.prevJobs = null; refresh();
});

/* ---------------- app ---------------- */
async function enterApp() {
  state.config = state.config || (await api("/api/config"));
  FX.resetSeen(); state.prevDues = state.prevJobs = null; $("#stats").innerHTML = "";
  await refresh();
  FX.hero(false);
  $("#login").classList.add("hidden"); $("#app").classList.remove("hidden");
  const live = state.config.gemini;
  $("#modeChip").textContent = live ? "● Gemini Live voice" : "● Offline voice";
  $("#modeChip").classList.toggle("live", live);
  $("#modeBanner").classList.toggle("hidden", live);
  if (!live) $("#modeBanner").innerHTML =
    `<span class="mb-tag">⚡ Offline voice mode</span>` +
    `<span class="mb-text"><b>No API key needed.</b> Your browser turns speech into text, and Yaari's own Hinglish + Tenglish engine understands it (no AI API). ` +
    `Add <code>GEMINI_API_KEY</code> to switch on Gemini Live for free-form conversation.</span>`;
  state.voice = live ? new LiveVoice(voiceCallbacks) : new OfflineVoice(voiceCallbacks, api);
  setupLangSel(live);
  renderExamples(); applyUiLang();
}

/* Language: Telugu is offered for repair/service shops. The choice is saved on the shop, so replies,
   the briefing and WhatsApp drafts all switch; the browser's speech recognition follows it too. */
function setupLangSel(live) {
  const shop = state.data.shop, sel = $("#langSel");
  sel.querySelector('[value="te-IN"]').hidden = shop.type !== "service";
  sel.querySelector('[value="en-IN"]').hidden = live;              // English STT only matters offline
  sel.value = shop.lang === "te" ? "te-IN" : (sel.value === "en-IN" && !live ? "en-IN" : "hi-IN");
  state.voice.lang = sel.value;
}
function applyUiLang() {
  const u = ui();
  $("#textInput").placeholder = u.placeholder;
  $("#talkH").textContent = u.talkH; $("#planH").textContent = u.planH; $("#speakBrief").textContent = u.planBtn;
  $("#sendBtn").textContent = u.send; $("#tryH").textContent = u.tryH; $("#hfLabel").innerHTML = u.hf;
  $("#chat").dataset.hint = u.hint;
  document.querySelectorAll(".tab").forEach((t) => (t.querySelector(".tab-l").textContent = u.tabs[t.dataset.tab]));
  $("#stats").innerHTML = ""; render();                          // stat labels are drawn by render()
  voiceCallbacks.onState(state.voice && state.voice.enabled ? "listening" : "idle");
}

let refreshTimer = null;
function scheduleRefresh() { clearTimeout(refreshTimer); refreshTimer = setTimeout(refresh, 250); }
async function refresh() {
  try { state.data = await api("/api/dashboard"); render(); } catch (e) { console.warn(e); }
}

function render() {
  const d = state.data, shop = d.shop;
  FX.lang = shop.lang || "hi";
  $("#shopName").textContent = shop.name;
  $("#shopMeta").textContent = ` · ${shop.type === "kirana" ? "Kirana store" : "Service shop"} · ${shop.owner_name} ji`;
  // briefing
  const b = d.briefing;
  $("#briefLines").innerHTML = b.lines.slice(1).map((l) => `<li>${esc(l)}</li>`).join("");
  const sug = b.suggestion;
  $("#suggestBtn").classList.toggle("hidden", !sug);
  if (sug) $("#suggestBtn").textContent = "✨ " + sug.text.replace(ui().sug, "") + "  → " + ui().yes;
  $("#briefCard").dataset.shop = shop.type;
  // Bharosa score: promises kept on time in the last 30 days
  const tr = b.bharosa, badge = $("#bharosa");
  badge.classList.toggle("hidden", !tr || tr.total < 3);
  if (tr && tr.total >= 3) {
    badge.className = "bharosa" + (tr.pct >= 85 ? "" : tr.pct >= 70 ? " mid" : " low");
    badge.querySelector(".b-txt").textContent = `Bharosa ${tr.pct}%`;
    badge.querySelector(".b-bar i").style.width = tr.pct + "%";
    badge.title = ui().bharosaTip(tr.kept, tr.total);
  }
  // stats (numbers count up / down when they change)
  const st = b.stats;
  const u = ui();
  const STATS = [["today", "orange"], ["overdue", "red"], ["ready", "green"], ["dues_total", ""]];
  if (!$("#stats").children.length)
    $("#stats").innerHTML = STATS.map(([k, c]) => `<div class="stat ${c}"><div class="v" data-k="${k}"></div><div class="l" data-l="${k}">${u.stats[k] || ""}</div></div>`).join("");
  STATS.forEach(([k]) => FX.countUp($(`[data-k="${k}"]`), st[k], k === "dues_total" ? inr : String));
  $('[data-l="dues_total"]').textContent = u.dues(st.dues_count);
  renderPromises(d.jobs); renderKhata(d.dues); renderActions(d.actions);
  FX.checkActions(d.actions);
}

function renderPromises(jobs) {
  const prev = state.prevJobs, now = {};
  jobs.forEach((j) => (now[j.id] = j.status + j.due_at));
  state.prevJobs = now;
  if (!jobs.length) { $("#tab-promises").innerHTML = `<div class="empty">Koi khula promise nahi. Boliye: "Ravi ki bike kal shaam tak ready"</div>`; return; }
  $("#tab-promises").innerHTML = jobs.map((j) => {
    const flash = prev && prev[j.id] !== now[j.id] ? " flash" : "";
    const pill = j.status === "ready" ? `<span class="pill ready">Ready</span>` : j.overdue ? `<span class="pill late">Late</span>` : `<span class="pill open">Open</span>`;
    const kind = { visit: "🏠 Visit", delivery: "🚚 Delivery", job: "🔧 Job" }[j.kind] || j.kind;
    const money = j.amount ? `${inr(j.amount)}${j.advance ? ` · ${inr(j.advance)} adv` : ""}` : "";
    return `<div class="row${flash}"><div class="main"><div class="title">${esc(j.title)}</div>
      <div class="sub">${esc(j.customer)} · ${esc(j.due_label)} ${money ? "· " + money : ""}</div></div>
      <span class="pill kind">${kind}</span>${pill}</div>`;
  }).join("");
}

function renderKhata(dues) {
  const prev = state.prevDues, now = {};
  dues.forEach((x) => (now[x.id] = x.balance));
  state.prevDues = now;
  if (!dues.length) { $("#tab-khata").innerHTML = `<div class="empty">Kisi ka udhaar baaki nahi 🎉</div>`; return; }
  const total = dues.reduce((s, x) => s + x.balance, 0);
  const u = ui();
  $("#tab-khata").innerHTML = `<div class="total-line"><span>${u.total}</span><span>${inr(total)}</span></div>` +
    dues.map((x) => `<div class="row${prev && prev[x.id] !== x.balance ? " flash" : ""}"><div class="icon">👤</div><div class="main"><div class="title">${esc(x.name)}</div>
      <div class="sub">${x.days ? u.days(x.days) : u.today} ${x.phone ? "· " + esc(x.phone) : "· " + u.noNum}</div></div>
      <div class="amt">${inr(x.balance)}</div></div>`).join("");
}

function renderActions(actions) {
  const pending = actions.filter((a) => a.status === "pending").length;
  $("#actionCount").textContent = pending || "";
  if (!actions.length) { $("#tab-actions").innerHTML = `<div class="empty">Yaari ke follow-ups, reminders aur orders yahan dikhenge.</div>`; return; }
  $("#tab-actions").innerHTML = actions.map((a) => {
    const t = new Date(a.created_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
    const btn = a.status === "pending" && a.wa_link
      ? `<a class="wa" href="${esc(a.wa_link)}" target="_blank" rel="noopener" data-done="${a.id}">${ui().wa}</a>`
      : a.status === "pending" ? `<button class="btn sm" data-done="${a.id}">${ui().done}</button>`
      : a.status === "done" ? `<span class="pill ready">Sent ✓</span>` : "";
    return `<div class="row ${a.status === "done" ? "done" : ""}"><div class="icon">${ICON[a.kind] || "•"}</div>
      <div class="main"><div class="title">${esc(a.title)}</div>
      <div class="sub">${a.message ? "“" + esc(a.message) + "”" : ""} <span class="muted">· ${t}</span></div></div>${btn}</div>`;
  }).join("");
}
$("#tab-actions").addEventListener("click", async (e) => {
  const el = e.target.closest("[data-done]"); if (!el) return;
  await api(`/api/actions/${el.dataset.done}/done`, { method: "POST" }).catch(() => {});
  scheduleRefresh();
});
function switchTab(name) {
  document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x.dataset.tab === name));
  document.querySelectorAll(".tab-body").forEach((x) => x.classList.toggle("hidden", x.id !== "tab-" + name));
}
document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => switchTab(t.dataset.tab)));
FX.onSwitchTab = switchTab;
FX.onSend = (id) => api(`/api/actions/${id}/done`, { method: "POST" }).then(scheduleRefresh).catch(() => {});

function renderExamples() {
  const shop = state.data.shop;
  const ex = EXAMPLES[`${shop.type}_${shop.lang}`] || EXAMPLES[shop.type] || EXAMPLES.kirana;
  $("#examples").innerHTML = ex.map((x) => `<button class="ex">${esc(x)}</button>`).join("");
}
$("#examples").addEventListener("click", (e) => { const b = e.target.closest(".ex"); if (b) sendText(b.textContent); });

/* ---------------- conversation ---------------- */
function addMsg(cls, text) {
  const div = document.createElement("div"); div.className = "msg " + cls; div.textContent = text;
  $("#chat").appendChild(div); $("#chat").scrollTop = $("#chat").scrollHeight; return div;
}
const TOOL_LABEL = {
  add_udhar: "Udhaar saved", record_payment: "Payment saved", add_opening_balance: "Purana hisaab saved", create_job: "Job card created",
  book_visit: "Visit booked", update_job: "Job updated", order_supplier: "Supplier order drafted", send_reminder: "Reminders drafted",
  send_message: "Message drafted", undo_last: "Undone", get_dues: "Khata checked", get_balance: "Balance checked", get_briefing: "Briefing",
  udhar: "Udhaar saved", payment: "Payment saved", job: "Job card created", visit: "Visit booked", job_ready: "Marked ready",
  job_done: "Marked delivered", order: "Supplier order drafted", reminder: "Reminders drafted", undo: "Undone", opening: "Purana hisaab saved",
  get_bharosa: "Bharosa score", bharosa: "Bharosa score",
};
const voiceCallbacks = {
  onState(s) {
    const mic = $("#micBtn"); mic.className = "mic" + (s === "idle" ? "" : " on " + s);
    mic.setAttribute("aria-label", s === "idle" ? "Start Yaari" : "Stop Yaari");
    $("#skipBtn").classList.toggle("hidden", s !== "speaking");
    $("#micState").textContent = ui()[s] || "";
    FX.meter(s);
  },
  onUser(text, final) {
    if (!state.liveUser) state.liveUser = addMsg("user", "");
    state.liveUser.textContent = state.voice instanceof LiveVoice ? state.liveUser.textContent + text : text;
  },
  onYaari(text) {
    if (!state.liveYaari) state.liveYaari = addMsg("yaari", "");
    state.liveYaari.textContent = state.voice instanceof LiveVoice ? state.liveYaari.textContent + text : text;
    $("#chat").scrollTop = $("#chat").scrollHeight;
    if (!(state.voice instanceof LiveVoice)) state.liveYaari = null;
  },
  onTurnEnd() { state.liveUser = null; state.liveYaari = null; },
  /* Telugu speech recognition writes Telugu script; the server sends back the Tenglish version */
  onHeard(text) {
    const users = document.querySelectorAll("#chat .msg.user");
    if (users.length) users[users.length - 1].textContent = text;
  },
  onTool(m) {
    const label = TOOL_LABEL[m.name]; const r = m.result || {};
    FX.receipt(m.name, r);
    if (!label) return;
    if (r.overload) addMsg("tool warn", ui().overload);
    else if (r.needs === "confirmation") addMsg("tool warn", ui().confirm);
    else if (r.needs === "choice") addMsg("tool warn", ui().choice);
    else if (r.ok !== false) addMsg("tool", "✓ " + label);
    state.liveYaari = null;
  },
  onData: scheduleRefresh,
  onError(msg) { addMsg("err", msg); },
};

/* mic button: green → start (listens immediately), red → stop */
$("#micBtn").addEventListener("click", () => {
  const v = state.voice; if (!v) return;
  if (!v.enabled) v.start(state.token, $("#handsFree").checked);
  else v.stop();
});
$("#skipBtn").addEventListener("click", () => state.voice && state.voice.skip && state.voice.skip());
try { $("#handsFree").checked = localStorage.getItem("yaari_handsfree") !== "0"; } catch (e) {}
$("#handsFree").addEventListener("change", (e) => {
  try { localStorage.setItem("yaari_handsfree", e.target.checked ? "1" : "0"); } catch (err) {}
  if (state.voice && state.voice.enabled) { state.voice.stop(); toast(e.target.checked ? "Hands-free on: mic dabaiye, phir 'Suno Yaari' boliye" : "Tap mode: mic dabake boliye"); }
});
$("#langSel").addEventListener("change", async (e) => {
  const v = e.target.value, lang = v === "te-IN" ? "te" : "hi";
  if (state.voice) { if (state.voice.enabled) state.voice.stop(); state.voice.lang = v; }   // live: next connect gets the new prompt
  if (lang !== state.data.shop.lang) {
    try { await api("/api/language", { method: "POST", body: JSON.stringify({ lang }) }); } catch (err) { toast(err.message); return; }
    await refresh(); renderExamples(); applyUiLang();
    toast(lang === "te" ? "Telugu on ayyindi. Mic nokki maatladandi." : "Hindi / Hinglish on");
  }
});
$("#textForm").addEventListener("submit", (e) => { e.preventDefault(); sendText($("#textInput").value); $("#textInput").value = ""; });

function sendText(text) {
  text = (text || "").trim(); if (!text || !state.voice) return;
  voiceCallbacks.onTurnEnd(); addMsg("user", text); voiceCallbacks.onTurnEnd();
  if (state.voice instanceof LiveVoice) {
    if (!state.voice.ws) { toast("Pehle mic button dabaiye: Yaari se live connect karein"); return; }
    if (state.voice.handsFree && !state.voice.awake) state.voice.wakeUp();
    state.voice.sendText(text);
  } else state.voice.send(text);
}

/* "Plan sunaao": a conversation, not a one-way readout. Yaari speaks the plan in her own voice
   and keeps listening, so the owner can simply answer the suggestion ("haan"). */
$("#speakBrief").addEventListener("click", async () => {
  const v = state.voice; if (!v) return;
  if (v instanceof LiveVoice) {
    if (!v.enabled) { await v.start(state.token, $("#handsFree").checked, ui().plan); return; }
    if (v.handsFree && !v.awake) v.wakeUp();
    v.sendText(ui().plan);
  } else {
    if (!v.enabled && v.supported) { v.enabled = true; v.handsFree = $("#handsFree").checked; }
    v.wake.stop(); v.awake = true;
    voiceCallbacks.onTurnEnd(); addMsg("user", ui().plan); voiceCallbacks.onTurnEnd();
    v.send(ui().plan);                                 // ends with a question → Yaari keeps listening
  }
});
$("#suggestBtn").addEventListener("click", async () => {
  const btn = $("#suggestBtn"); btn.disabled = true;
  try {
    const r = await api("/api/suggestion/accept", { method: "POST" });
    voiceCallbacks.onTurnEnd(); addMsg("yaari", r.say); voiceCallbacks.onTurnEnd();
    toast("✓ " + r.say); refresh();
  } catch (e) { toast(e.message); } finally { btn.disabled = false; }
});

if ("speechSynthesis" in window) speechSynthesis.getVoices();
setInterval(() => { if (state.token && !document.hidden) refresh(); }, 30000);
const demoParam = new URLSearchParams(location.search).get("demo");   // /?demo=kirana or /?demo=service
if (demoParam) api("/api/demo-login/" + demoParam, { method: "POST" }).then((r) => setToken(r.token)).catch(() => FX.hero(true));
else if (state.token) enterApp().catch(logout);
else FX.hero(true);
