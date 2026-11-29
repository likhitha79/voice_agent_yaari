/* Demo visual effects. Each one makes "voice → Yaari understood → Yaari acted" visible:
 *  receipt()      – big "✓ saved" card that flies into the right tab
 *  checkActions() – WhatsApp phone mockup that types out the message Yaari drafted
 *  meter()        – live mic waveform under the mic button
 *  countUp()      – animated numbers in the stat tiles
 *  hero()         – login-page animation of spoken sentence → record → WhatsApp
 */
const FX = (() => {
  const inr = (n) => "₹" + Number(n || 0).toLocaleString("en-IN");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const first = (s) => String(s || "").split(/(?<=[.!?])\s/)[0];
  const when = (iso) => {
    try { return new Date(iso).toLocaleString("en-IN", { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }); }
    catch (e) { return ""; }
  };
  let onSend = null, onSwitchTab = null, lang = "hi";

  /* ------------------------------------------------------------ receipt cards */
  const KIND = {
    add_udhar: "udhar", udhar: "udhar", record_payment: "payment", payment: "payment", add_opening_balance: "opening", opening: "opening",
    create_job: "job", job: "job", book_visit: "visit", visit: "visit", update_job: "update", job_ready: "update", job_done: "update",
    order_supplier: "order", order: "order", send_reminder: "reminder", reminder: "reminder", send_message: "message", undo_last: "undo", undo: "undo",
  };
  const R = {
    hi: { udhar: "udhaar", total: "total baaki", jama: "jama", left: "baaki", clear: "hisaab clear ✓", opening: "Purana hisaab",
          job: "Job card bana", visit: "Visit booked", ready: "Ready! Customer ko message", done: "Delivered, job band",
          cancelled: "Job cancelled", updated: "Job updated", order: "Supplier order", reminders: "reminder taiyaar",
          waReady: "WhatsApp pe bhejne ke liye ready", message: "Message taiyaar" },
    te: { udhar: "baaki", total: "total baaki", jama: "jama", left: "baaki", clear: "lekka clear ✓", opening: "Paata baaki",
          job: "Job card ready", visit: "Visit book ayyindi", ready: "Ready! Customer ki message", done: "Delivery ayyindi, job close",
          cancelled: "Job cancel", updated: "Job update", order: "Supplier order", reminders: "reminders ready",
          waReady: "WhatsApp lo pampadaniki ready", message: "Message ready" },
  };
  let live = 0;
  function receipt(name, r) {
    const k = KIND[name];
    if (!k || !r || r.ok === false || r.needs) return;
    let icon, head, sub, tab = null, tone = "green";
    const L = R[lang] || R.hi;                                    // receipt follows the shop's language
    switch (k) {
      case "udhar": icon = "📒"; head = `+ ${inr(r.amount)} ${L.udhar}`; sub = `${r.customer} · ${L.total} ${inr(r.balance)}`; tab = "khata"; tone = "orange"; break;
      case "payment": icon = "💵"; head = `${inr(r.amount)} ${L.jama}`; sub = `${r.customer} · ${r.balance > 0 ? L.left + " " + inr(r.balance) : L.clear}`; tab = "khata"; break;
      case "opening": icon = "📖"; head = L.opening; sub = r.customer ? `${r.customer} · ${inr(r.amount)}` : first(r.say); tab = "khata"; tone = "orange"; break;
      case "job": icon = "🔧"; head = L.job; sub = `${r.customer}${r.due ? " · " + when(r.due) : ""}`; tab = "promises"; tone = "blue"; break;
      case "visit": icon = "🏠"; head = L.visit; sub = `${r.customer}${r.due ? " · " + when(r.due) : ""}`; tab = "promises"; tone = "blue"; break;
      case "update":
        icon = { ready: "✅", done: "🏁" }[r.status] || "✖";
        head = L[r.status] || L.updated;
        sub = first(r.say); tab = "promises"; break;
      case "order": icon = "📦"; head = L.order; sub = r.supplier || first(r.say); tab = "actions"; tone = "blue"; break;
      case "reminder": if (!r.count) return; icon = "💰"; head = `${r.count} ${L.reminders}`; sub = L.waReady; tab = "actions"; tone = "orange"; break;
      case "message": icon = "💬"; head = L.message; sub = first(r.say); tab = "actions"; break;
      case "undo": icon = "↩️"; head = "Undo"; sub = String(r.say || "").replace(/^(?:Theek hai, hata diya|Sare, teesesaanu):\s*/, ""); tone = "red"; break;
    }
    const el = document.createElement("div");
    el.className = `receipt ${tone}`;
    el.style.top = 86 + live * 86 + "px";
    el.innerHTML = `<div class="r-icon">${icon}</div><div class="r-body"><div class="r-head">${esc(head)}</div><div class="r-sub">${esc(sub || "")}</div></div><div class="r-check">✓ saved</div>`;
    document.body.appendChild(el); live++;
    requestAnimationFrame(() => requestAnimationFrame(() => el.classList.add("in")));
    setTimeout(() => {
      const target = tab && document.querySelector(`.tab[data-tab="${tab}"]`);
      if (target && target.offsetParent) {
        const a = el.getBoundingClientRect(), b = target.getBoundingClientRect();
        const dx = b.left + b.width / 2 - (a.left + a.width / 2), dy = b.top + b.height / 2 - (a.top + a.height / 2);
        el.classList.add("fly");
        el.style.transform = `translate(calc(-50% + ${dx}px), ${dy}px) scale(.12)`;
        setTimeout(() => {
          onSwitchTab && onSwitchTab(tab);
          target.classList.remove("pulse"); void target.offsetWidth; target.classList.add("pulse");
        }, 520);
      } else el.classList.remove("in");
      setTimeout(() => { el.remove(); live = Math.max(0, live - 1); }, 750);
    }, 2300);
  }

  /* ------------------------------------------------------------ WhatsApp phone preview */
  let seen = null;
  function resetSeen() { seen = null; }
  function checkActions(actions) {
    const max = actions.reduce((m, a) => Math.max(m, a.id), 0);
    if (seen === null) { seen = max; return; }                 // first load: don't replay history
    const fresh = actions.filter((a) => a.id > seen && a.message && a.status === "pending").sort((a, b) => a.id - b.id);
    seen = Math.max(seen, max);
    if (fresh.length) setTimeout(() => phone(fresh[fresh.length - 1], fresh.length - 1), 900);
  }
  function phone(a, more) {
    document.getElementById("phone")?.remove();
    const el = document.createElement("div");
    el.id = "phone"; el.className = "phone";
    const initials = (a.to_name || "?").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
    const t = new Date().toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
    el.innerHTML = `
      <div class="ph-label"><span>✨ Yaari ne WhatsApp taiyaar kiya${more > 0 ? ` <b>+${more} aur</b>` : ""}</span><button class="ph-close" aria-label="Close">×</button></div>
      <div class="ph-screen">
        <div class="ph-top"><span class="ph-back">‹</span><span class="ph-av">${esc(initials)}</span>
          <div class="ph-who"><b>${esc(a.to_name || "Customer")}</b><small>online</small></div></div>
        <div class="ph-chat">
          <div class="ph-typing"><i></i><i></i><i></i></div>
          <div class="ph-bubble hidden"><span class="ph-text"></span><span class="ph-time">${t} ✓✓</span></div>
        </div>
        <div class="ph-bar"><span class="ph-input">Message</span>
          ${a.wa_link ? `<a class="ph-send" href="${esc(a.wa_link)}" target="_blank" rel="noopener" title="WhatsApp pe bhejo">➤</a>` : ""}</div>
      </div>`;
    document.body.appendChild(el);
    requestAnimationFrame(() => requestAnimationFrame(() => el.classList.add("in")));
    let timer;
    const close = () => { el.classList.remove("in"); setTimeout(() => el.remove(), 450); };
    const arm = (ms) => { clearTimeout(timer); timer = setTimeout(close, ms); };
    setTimeout(() => {
      el.querySelector(".ph-typing")?.remove();
      const bubble = el.querySelector(".ph-bubble"), text = el.querySelector(".ph-text");
      if (!bubble) return;
      bubble.classList.remove("hidden");
      let i = 0; const msg = a.message || "";
      const tick = () => { text.textContent = msg.slice(0, (i += 3)); if (i < msg.length) setTimeout(tick, 16); };
      tick();
    }, 1100);
    el.querySelector(".ph-close").onclick = close;
    el.querySelector(".ph-send")?.addEventListener("click", () => { onSend && onSend(a.id); setTimeout(close, 300); });
    el.addEventListener("mouseenter", () => clearTimeout(timer));
    el.addEventListener("mouseleave", () => arm(4000));
    arm(10000);
  }

  /* ------------------------------------------------------------ mic waveform */
  const M = { mode: "idle", stream: null, analyser: null, raf: 0, data: null, t: 0 };
  async function meter(mode) {
    M.mode = mode;
    if (mode === "idle") { stopMeter(); return; }
    if (!M.raf) M.raf = requestAnimationFrame(draw);
    if (!M.stream && (mode === "listening" || mode === "sleeping")) {
      try {
        M.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const ctx = (M.ctx = M.ctx || new (window.AudioContext || window.webkitAudioContext)());
        const src = ctx.createMediaStreamSource(M.stream);
        M.analyser = ctx.createAnalyser(); M.analyser.fftSize = 256; M.analyser.smoothingTimeConstant = 0.75;
        M.data = new Uint8Array(M.analyser.frequencyBinCount);
        src.connect(M.analyser);
        if (M.mode === "idle") stopMeter();
      } catch (e) { /* visual only */ }
    }
  }
  function stopMeter() {
    cancelAnimationFrame(M.raf); M.raf = 0;
    if (M.stream) { M.stream.getTracks().forEach((t) => t.stop()); M.stream = null; M.analyser = null; }
    const c = document.getElementById("meter"); if (c) c.getContext("2d").clearRect(0, 0, c.width, c.height);
  }
  function draw() {
    const c = document.getElementById("meter");
    if (!c) { M.raf = 0; return; }
    const g = c.getContext("2d"), W = (c.width = c.clientWidth * devicePixelRatio), H = (c.height = c.clientHeight * devicePixelRatio);
    const css = getComputedStyle(document.documentElement);
    const color = { listening: css.getPropertyValue("--green"), sleeping: "#6d5bb0", speaking: css.getPropertyValue("--blue") }[M.mode] || css.getPropertyValue("--muted");
    const bars = 32, gap = W / bars, bw = gap * 0.55;
    if (M.analyser) M.analyser.getByteFrequencyData(M.data);
    M.t += 0.08;
    g.clearRect(0, 0, W, H); g.fillStyle = color.trim();
    for (let i = 0; i < bars; i++) {
      const mid = Math.abs(i - bars / 2) / (bars / 2);          // centre bars taller
      let v;
      if (M.mode === "speaking") v = 0.35 + 0.35 * Math.sin(M.t * 2 + i * 0.5) * Math.sin(M.t * 0.7 + i);
      else if (M.mode === "thinking" || M.mode === "connecting") v = 0.12 + 0.1 * Math.sin(M.t * 3 - i * 0.4);
      else if (M.analyser) v = (M.data[2 + Math.floor((i < bars / 2 ? bars / 2 - i : i - bars / 2) * 1.6)] / 255) * (M.mode === "sleeping" ? 0.35 : 1);
      else v = 0.05;
      const h = Math.max(H * 0.08, Math.abs(v) * H * (1 - mid * 0.5));
      const x = i * gap + (gap - bw) / 2;
      g.globalAlpha = M.mode === "sleeping" ? 0.45 : 0.9;
      g.beginPath(); g.roundRect ? g.roundRect(x, (H - h) / 2, bw, h, bw / 2) : g.rect(x, (H - h) / 2, bw, h); g.fill();
    }
    M.raf = requestAnimationFrame(draw);
  }

  /* ------------------------------------------------------------ count-up numbers */
  function countUp(el, to, fmt = String) {
    if (!el) return;
    const from = Number(el.dataset.v ?? to);
    el.dataset.v = to;
    if (from === to) { el.textContent = fmt(to); return; }
    const t0 = performance.now(), d = 800;
    el.parentElement?.classList.remove("bump"); void el.offsetWidth; el.parentElement?.classList.add("bump");
    const step = (t) => {
      const p = Math.min(1, (t - t0) / d), e = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(Math.round(from + (to - from) * e));
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  /* ------------------------------------------------------------ login hero */
  // Each scene shows its own shop photo, so the hero cycles through shop types.
  // `group` lights up the matching shop pill under the banner. The tailor photo is optional:
  // until /static/img/tailor.jpg exists, the gradient behind it shows instead.
  const SHOPS = {
    auto: { group: "auto", img: "/static/img/auto-workshop.jpg", pos: "50% 45%", tag: "🔧 Auto repair · Telugu lo" },
    kirana: { group: "kirana", img: "/static/img/kirana-shopkeeper.jpg", pos: "54% 40%", tag: "🛒 Kirana store · Annapurna" },
    kirana2: { group: "kirana", img: "/static/img/kirana-inside.jpg", pos: "55% 45%", tag: "🛒 Kirana store · Annapurna" },
    tailor: { group: "tailor", img: "/static/img/tailor.jpg", pos: "50% 40%", tag: "🧵 Tailor · Laxmi Tailors",
      fallback: "radial-gradient(circle at 75% 35%, #b0306a 0%, #5b1f4a 45%, #24101f 100%)" },
    auto_te: { group: "auto", img: "/static/img/auto-workshop.jpg", pos: "65% 40%", tag: "🔧 Auto repair · Telugu lo" },
    ac: { group: "ac", img: "/static/img/auto-workshop.jpg", pos: "30% 50%", tag: "❄️ AC & home service · Telugu lo" },
  };
  const SCRIPTS = [
    { shop: "kirana", say: "Sharma ji ne 450 ka saamaan udhaar liya.", icon: "📒", head: "+ ₹450 udhaar", sub: "Sharma ji · total baaki ₹1,650",
      wa: "Namaste Sharma ji, Annapurna Kirana mein aapka ₹1,650 baaki hai." },
    { shop: "auto", say: "Suno Yaari, Ravi bike brake pad maarchaali, repu saayantram lopu ready, 800 avutundi.", icon: "🔧", head: "Job card ready",
      sub: "Ravi · Splendor · repu 6 gantala lopu · ₹800", wa: "Namaste Ravi, mee bike repu saayantram ready avutundi. Bill ₹800. – Balaji Auto" },
    { shop: "auto_te", say: "Anita Activa ready ayyindi.", icon: "✅", head: "Ready! Customer ki message",
      sub: "Anita · Activa · ₹600 ivvaali", wa: "Namaste Anita, mee Activa ready ayyindi. Bill ₹900, ₹300 advance ichaaru, inka ₹600 ivvaali. – Balaji Auto" },
    { shop: "tailor", say: "Priya ji ka blouse aur salwar suit, shaadi se pehle 5 tareekh tak. 500 advance mile.", icon: "🧵", head: "Silai order bana", sub: "Priya ji · 2 kapde · 5 Dec · ₹500 advance",
      wa: "Namaste Priya ji, aapke kapde ready hain. Baaki ₹700. – Laxmi Tailors" },
    { shop: "ac", say: "Sanivaaram 11 gantalaku Kumar sir intiki AC service.", icon: "🏠", head: "Visit book ayyindi", sub: "Kumar sir · Sanivaaram 11 gantalaku",
      wa: "Namaste Kumar sir, Sanivaaram 11 gantalaku AC service visit confirm. – Balaji Care" },
    { shop: "kirana2", say: "Rice 5 bags khatam, supplier ko order bhejo.", icon: "📦", head: "Supplier order", sub: "Agarwal Traders · Rice 5 bags",
      wa: "Namaste Agarwal ji, order: Rice 5 bags. Kab tak bhej denge?" },
  ];
  Object.values(SHOPS).forEach((x) => { new Image().src = x.img; });   // preload so crossfades don't flash
  function showShop(key) {
    const shop = SHOPS[key], photos = document.querySelectorAll(".hero-photo"), tag = document.getElementById("heroTag");
    if (tag) tag.textContent = shop.tag;
    document.querySelectorAll("#heroDots [data-group]").forEach((d) => d.classList.toggle("on", d.dataset.group === shop.group));
    if (photos.length < 2) return;
    const cur = [...photos].find((p) => p.classList.contains("show")) || photos[0];
    if (cur.dataset.key === key) return;
    const next = cur === photos[0] ? photos[1] : photos[0];
    next.dataset.key = key;
    next.style.backgroundImage = `url('${shop.img}')` + (shop.fallback ? `, ${shop.fallback}` : "");
    next.style.backgroundPosition = shop.pos;
    next.classList.add("show"); cur.classList.remove("show");
  }
  let heroTimer = null;
  function hero(on) {
    const stage = document.getElementById("heroStage");
    clearTimeout(heroTimer);
    if (!on || !stage) return;
    let i = 0;
    const play = () => {
      const s = SCRIPTS[i++ % SCRIPTS.length];
      showShop(s.shop);
      stage.innerHTML = `
        <div class="hs say"><span class="hs-mic">🎙️</span><span class="hs-text"></span></div>
        <div class="hs card"><span class="hs-icon">${s.icon}</span><div><b>${esc(s.head)}</b><small>${esc(s.sub)}</small></div><span class="hs-ok">✓</span></div>
        <div class="hs wa"><span class="hs-wa">WhatsApp</span>${esc(s.wa)}</div>`;
      const [say, card, wa] = stage.querySelectorAll(".hs");
      const text = stage.querySelector(".hs-text");
      requestAnimationFrame(() => say.classList.add("in"));
      let k = 0; const type = () => { text.textContent = s.say.slice(0, (k += 2)); if (k < s.say.length) setTimeout(type, 28); }; type();
      setTimeout(() => card.classList.add("in"), 1900);
      setTimeout(() => wa.classList.add("in"), 2900);
      setTimeout(() => stage.querySelectorAll(".hs").forEach((x) => x.classList.add("out")), 5600);
      heroTimer = setTimeout(play, 6200);
    };
    play();
  }

  return {
    receipt, checkActions, resetSeen, meter, countUp, hero,
    set onSend(fn) { onSend = fn; }, set onSwitchTab(fn) { onSwitchTab = fn; }, set lang(v) { lang = v; },
  };
})();
