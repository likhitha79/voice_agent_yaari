/* Voice layer.
 *  WakeWord     – listens only for "Yaari" while asleep (nothing is sent to the AI)
 *  LiveVoice    – Gemini Live over WebSocket (16 kHz PCM up, 24 kHz PCM down, barge-in)
 *  OfflineVoice – browser SpeechRecognition + speechSynthesis + Yaari rule engine (fallback when Gemini Live is off)
 *
 * Hands-free flow: sleeping --"Yaari"--> awake (conversation) --8s quiet / "bas"--> sleeping
 * Callbacks: onState, onUser, onYaari, onTurnEnd, onTool, onData, onError
 */
/* Fixed phrase pair:  "Suno Yaari" → start listening   ·   "Bas Yaari" → stop listening
 * "yaari" alone is an everyday word (friendship), so the two-word phrase avoids accidental wakes. */
const SLEEP_AFTER_MS = 20000;     // safety net only: owner forgot to say "Bas Yaari"
const SLEEP_SOON_MS = 2500;       // after "Bas Yaari": let her say a short goodbye, then sleep
const PREROLL_CHUNKS = 30;        // ~2.5 s of audio kept while asleep, so "Suno Yaari, Sharma ji ka 450..." works in one breath
/* Telugu: "Suno Yaari" still works (it's the product's name), plus "Vinu Yaari" / "Chaalu Yaari" */
const YAARI = "(?:yaari|yari|yaary|yaaree|yarri|yaar|यारी|यारि|यारीं|यार|యారీ|యారి|యారి|యారీ)";
const WAKE_RE = new RegExp(`(?:^|[\\s,.!?])(?:suno|sunno|sun|suna|vinu|vinandi|सुनो|सुन|सुनना|సునో|సునొ|విను|వినండి)[\\s,]+${YAARI}(?=$|[\\s,.!?])`, "i");
const BYE_RE = new RegExp(`(?:^|[\\s,.!?])(?:bas|bus|chalu|chaalu|बस|బస్|చాలు)[\\s,]+${YAARI}(?=$|[\\s,.!?])`, "i");
const BYE_SAY = { "te-IN": "Sare! Avasaram aithe Suno Yaari anandi.", default: "Theek hai! Zarurat ho to suno yaari boliye." };
const ASKS_BACK = /\?\s*$|boliye\.?$|cheppandi\.?$/i;  // Yaari asked something: keep listening

function findWake(text) {
  const m = text.match(WAKE_RE);
  if (!m) return null;
  return text.slice(m.index + m[0].length).replace(/^[\s,.!?]+/, "").trim();
}

function chime(up = true) {
  try {
    const ctx = (chime.ctx = chime.ctx || new (window.AudioContext || window.webkitAudioContext)());
    if (ctx.state === "suspended") ctx.resume();
    const t = ctx.currentTime, o = ctx.createOscillator(), g = ctx.createGain();
    o.type = "sine";
    o.frequency.setValueAtTime(up ? 660 : 880, t);
    o.frequency.exponentialRampToValueAtTime(up ? 990 : 520, t + 0.14);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.18, t + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.22);
    o.connect(g); g.connect(ctx.destination); o.start(t); o.stop(t + 0.25);
  } catch (e) {}
}

class WakeWord {
  constructor(onWake, onError) {
    this.onWake = onWake; this.onError = onError; this.on = false; this.rec = null; this.lang = "hi-IN";
    this.SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  }
  get supported() { return !!this.SR; }
  start() {
    if (!this.SR || this.on) return;
    this.on = true; this._spawn();
  }
  _spawn() {
    const rec = new this.SR();
    rec.lang = this.lang; rec.continuous = true; rec.interimResults = true;
    let firedFor = -1;
    rec.onresult = (e) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i], rest = findWake(r[0].transcript);
        if (rest === null) continue;
        if (r.isFinal) this.onWake(rest, true);
        else if (firedFor !== i) { firedFor = i; this.onWake(rest, false); }
      }
    };
    rec.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") { this.on = false; this.onError && this.onError("Mic permission chahiye (wake word)"); }
    };
    rec.onend = () => { this.rec = null; if (this.on) setTimeout(() => this.on && !this.rec && this._spawn(), 150); };
    this.rec = rec;
    try { rec.start(); } catch (e) {}
  }
  stop() {
    this.on = false;
    if (this.rec) { try { this.rec.abort(); } catch (e) {} this.rec = null; }
  }
}

/* ------------------------------------------------------------------ Gemini Live */
class LiveVoice {
  constructor(cb) {
    this.cb = cb; this.ws = null; this.ctx = null; this.stream = null; this.node = null;
    this.nextStart = 0; this.sources = []; this.enabled = false; this.handsFree = true; this.awake = false;
    this.preroll = []; this.lastActivity = 0; this.sleepSoon = false; this.timer = null;
    this.wake = new WakeWord(() => this.wakeUp(), (m) => this.cb.onError(m));
  }
  set lang(v) { this.wake.lang = v; }        // only the local wake-word listener needs it; Gemini hears any language

  /* firstText: optional request to send once connected (e.g. "Aaj ka plan batao"). No automatic greeting. */
  async start(token, handsFree = true, firstText = null) {
    this.token = token; this.handsFree = handsFree && this.wake.supported; this.enabled = true; this.firstText = firstText;
    this.ctx = this.ctx || new (window.AudioContext || window.webkitAudioContext)();
    if (this.ctx.state === "suspended") await this.ctx.resume();
    if (!this._worklet) { await this.ctx.audioWorklet.addModule("/static/pcm-processor.js"); this._worklet = true; }
    try { await this._startMic(); } catch (e) { this.cb.onError("Mic permission nahi mili"); this.stop(); return; }
    this.awake = true; this.lastActivity = Date.now();       // owner tapped: listen right away
    chime(true);
    this._connect();
    this.timer = setInterval(() => this._tick(), 400);
  }

  _connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws?token=${encodeURIComponent(this.token)}`);
    ws.binaryType = "arraybuffer"; this.ws = ws;
    this.cb.onState("connecting");
    ws.onopen = () => {
      if (this.firstText) { this.sendText(this.firstText); this.firstText = null; }
      this._flush();
      this.cb.onState(this.awake ? "listening" : "sleeping");
    };
    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string") {
        if (this.skipping) return;                            // owner pressed Skip: drop the rest of this reply
        this._play(ev.data); this.cb.onState("speaking"); return;
      }
      const m = JSON.parse(ev.data);
      if (m.type === "turn_complete" || m.type === "interrupted" || m.type === "user") this.skipping = false;
      if (m.type === "yaari" && this.skipping) return;
      if (m.type === "user") {
        this.lastActivity = Date.now();
        this.turnText = (this.turnText || "") + m.text;       // transcripts arrive in pieces
        if (BYE_RE.test(this.turnText)) this.sleepSoon = true;
        this.cb.onUser(m.text, false);
      } else if (m.type === "yaari") { this.lastActivity = Date.now(); this.cb.onYaari(m.text, false); }
      else if (m.type === "turn_complete") { this.turnText = ""; this.cb.onTurnEnd(); if (!this.sources.length) this.cb.onState(this.awake ? "listening" : "sleeping"); }
      else if (m.type === "interrupted") { this._stopPlayback(); this.cb.onTurnEnd(); }
      else if (m.type === "tool_call") { this.lastActivity = Date.now(); this.cb.onTool(m); this.cb.onData(); }
      else if (m.type === "error") this.cb.onError(m.error);
    };
    ws.onclose = () => {
      if (this.ws === ws) this.ws = null;
      if (!this.enabled) return;
      if (this.handsFree) { if (this.awake) this.sleep(); }  // reconnects on next "Yaari"
      else this.stop();
    };
    ws.onerror = () => this.cb.onError("Live connection error");
  }

  sendText(text) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) { this.lastActivity = Date.now(); this.ws.send(JSON.stringify({ text })); }
  }

  /* Skip: stop Yaari mid-sentence and go back to listening */
  skip() {
    this.skipping = true; this._stopPlayback(); this.lastActivity = Date.now();
    this.cb.onTurnEnd(); this.cb.onState(this.awake ? "listening" : "sleeping");
  }

  wakeUp() {
    if (!this.enabled || this.awake) return;
    this.awake = true; this.sleepSoon = false; this.turnText = ""; this.lastActivity = Date.now();
    this.wake.stop(); chime(true);
    if (!this.ws) this._connect(false); else this._flush();
    this.cb.onState("listening");
  }

  sleep() {
    if (!this.enabled) return;
    this.awake = false; this.preroll = []; this.sleepSoon = false;
    if (!this.handsFree) return;
    chime(false); this.wake.start(); this.cb.onState("sleeping");
  }

  stop() {
    this.enabled = false; this.awake = false; this.preroll = [];
    clearInterval(this.timer); this.wake.stop(); this._stopMic(); this._stopPlayback();
    if (this.ws) { try { this.ws.close(); } catch (e) {} this.ws = null; }
    this.cb.onState("idle");
  }

  _tick() {
    if (!this.handsFree || !this.awake) return;
    if (this.sources.length) { this.lastActivity = Date.now(); return; }   // Yaari is speaking
    if (Date.now() - this.lastActivity > (this.sleepSoon ? SLEEP_SOON_MS : SLEEP_AFTER_MS)) this.sleep();
  }

  _flush() {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    for (const c of this.preroll) this.ws.send(c);
    this.preroll = [];
  }

  async _startMic() {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.ctx, "pcm-processor");
    this.node.port.onmessage = (e) => {
      const pcm = toPcm16(downsample(e.data, this.ctx.sampleRate, 16000));
      const open = this.ws && this.ws.readyState === WebSocket.OPEN;
      if (this.awake && open) this.ws.send(pcm);
      else {
        // asleep: keep only a short rolling buffer locally, nothing leaves the device
        this.preroll.push(pcm);
        const cap = this.awake ? PREROLL_CHUNKS * 4 : PREROLL_CHUNKS;   // awake but reconnecting: buffer more
        while (this.preroll.length > cap) this.preroll.shift();
      }
    };
    const mute = this.ctx.createGain(); mute.gain.value = 0;
    src.connect(this.node); this.node.connect(mute); mute.connect(this.ctx.destination);
  }

  _stopMic() {
    if (this.stream) { this.stream.getTracks().forEach((t) => t.stop()); this.stream = null; }
    if (this.node) { this.node.disconnect(); this.node = null; }
  }

  _play(buf) {
    const pcm = new Int16Array(buf), f = new Float32Array(pcm.length);
    for (let i = 0; i < pcm.length; i++) f[i] = pcm[i] / 32768;
    const b = this.ctx.createBuffer(1, f.length, 24000); b.getChannelData(0).set(f);
    const s = this.ctx.createBufferSource(); s.buffer = b; s.connect(this.ctx.destination);
    this.nextStart = Math.max(this.ctx.currentTime, this.nextStart);
    s.start(this.nextStart); this.nextStart += b.duration;
    this.sources.push(s);
    s.onended = () => {
      this.sources = this.sources.filter((x) => x !== s);
      if (!this.sources.length && this.enabled) { this.lastActivity = Date.now(); this.cb.onState(this.awake ? "listening" : "sleeping"); }
    };
  }

  _stopPlayback() {
    this.sources.forEach((s) => { try { s.stop(); } catch (e) {} });
    this.sources = []; if (this.ctx) this.nextStart = this.ctx.currentTime;
  }
}

/* ------------------------------------------------------------------ Offline fallback */
class OfflineVoice {
  constructor(cb, api) {
    this.cb = cb; this.api = api; this.rec = null;
    this.enabled = false; this.handsFree = true; this.awake = false;
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    this.supported = !!SR; this.SR = SR;
    this.wake = new WakeWord((rest, isFinal) => this._onWake(rest, isFinal), (m) => this.cb.onError(m));
    this.lang = "hi-IN";
  }
  get lang() { return this._lang; }
  set lang(v) { this._lang = v; this.wake.lang = v; }

  start(_token, handsFree = true) {
    if (!this.supported) { this.cb.onError("Is browser mein voice nahi hai. Chrome/Edge use karein ya type karein."); return; }
    this.enabled = true; this.handsFree = handsFree;
    chime(true); this.listen();                       // owner tapped: listen right away
  }

  _onWake(rest, isFinal) {
    if (!isFinal || !this.enabled) return;            // wait for the full sentence after "Yaari"
    this.wake.stop(); this.awake = true; chime(true);
    if (rest && rest.split(/\s+/).length >= 2) {      // "Yaari, Sharma ji ka 450 udhaar" in one breath
      this.cb.onUser(rest, true); this.cb.onTurnEnd(); this.send(rest);
    } else this.listen();
  }

  wakeUp() { if (!this.enabled) return; this.wake.stop(); this.awake = true; chime(true); this.listen(); }

  /* Skip: cancelling speech fires the utterance's end handler, which moves on to listening */
  skip() { speechSynthesis.cancel(); }

  sleep() {
    if (!this.enabled) return;
    this.awake = false;
    if (this.rec) { try { this.rec.abort(); } catch (e) {} this.rec = null; }
    if (!this.handsFree) { this.cb.onState("idle"); return; }
    this.wake.start(); this.cb.onState("sleeping");
  }

  _afterTurn() {
    if (!this.enabled) { this.cb.onState("idle"); return; }
    this.handsFree ? this.sleep() : this.stop();
  }

  listen() {
    speechSynthesis.cancel();
    const rec = new this.SR();
    rec.lang = this.lang; rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
    let finalText = "";
    rec.onstart = () => { this.awake = true; this.cb.onState("listening"); };
    rec.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) finalText += e.results[i][0].transcript; else interim += e.results[i][0].transcript;
      }
      this.cb.onUser(finalText || interim, false);
    };
    rec.onerror = (e) => { if (e.error !== "no-speech" && e.error !== "aborted") this.cb.onError("Mic error: " + e.error); };
    rec.onend = () => {
      if (this.rec !== rec) return;
      this.rec = null;
      const text = finalText.trim();
      if (!text) { this._afterTurn(); return; }
      this.cb.onTurnEnd();
      if (BYE_RE.test(text) && text.split(/\s+/).length <= 4) {
        const bye = BYE_SAY[this.lang] || BYE_SAY.default;
        this.cb.onYaari(bye, true);
        this.speak(bye, () => (this.enabled && this.handsFree ? this.sleep() : this.stop()));
        return;
      }
      this.send(text);
    };
    this.rec = rec; rec.start();
  }

  stop() {
    this.enabled = false; this.awake = false; this.wake.stop();
    if (this.rec) { try { this.rec.abort(); } catch (e) {} this.rec = null; }
    speechSynthesis.cancel(); this.cb.onState("idle");
  }

  async send(text) {
    this.wake.stop();                                  // don't let Yaari's own voice wake her up
    this.cb.onState("thinking");
    try {
      const res = await this.api("/api/command", { method: "POST", body: JSON.stringify({ text }) });
      if (res.heard && this.cb.onHeard) this.cb.onHeard(res.heard);
      this.cb.onYaari(res.say, true);
      this.cb.onTool({ name: res.intent, result: res });
      this.cb.onData();
      // stay in the conversation until "Bas Yaari" (hands-free) or when Yaari asked a question
      const followUp = ASKS_BACK.test(res.say || "");
      this.speak(res.say, () => (this.enabled && (followUp || this.handsFree) ? this.listen() : this._afterTurn()));
    } catch (e) { this.cb.onError(e.message); this._afterTurn(); }
  }

  speak(text, done) {
    if (!text || !("speechSynthesis" in window)) { done && done(); return; }
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text.replace(/₹/g, "").replace(/(\d),(\d)/g, "$1$2"));
    // Hinglish and Tenglish are both written in English letters: an Indian voice reads both naturally
    const want = /[ఀ-౿]/.test(text) ? "te-IN" : "hi-IN";
    u.voice = pickVoice(want);
    u.lang = u.voice ? u.voice.lang : want; u.rate = 1.02;
    u.onend = () => done && done(); u.onerror = () => done && done();
    this.cb.onState("speaking");
    speechSynthesis.speak(u);
  }
}

function pickVoice(lang) {
  const voices = speechSynthesis.getVoices().filter((v) => v.lang.replace("_", "-") === lang);
  // prefer natural / online voices, they sound far less robotic
  return voices.find((v) => /natural|online|google/i.test(v.name)) || voices[0] ||
    (lang === "hi-IN" ? speechSynthesis.getVoices().find((v) => v.lang.startsWith("en-IN")) : null) || null;
}

function downsample(buf, from, to) {
  if (from === to) return buf;
  const ratio = from / to, out = new Float32Array(Math.round(buf.length / ratio));
  let o = 0, b = 0;
  while (o < out.length) {
    const next = Math.round((o + 1) * ratio); let acc = 0, n = 0;
    for (let i = b; i < next && i < buf.length; i++) { acc += buf[i]; n++; }
    out[o++] = n ? acc / n : 0; b = next;
  }
  return out;
}
function toPcm16(f) {
  const out = new Int16Array(f.length);
  for (let i = 0; i < f.length; i++) out[i] = Math.max(-1, Math.min(1, f[i])) * 0x7fff;
  return out.buffer;
}
