// Snipt-redigeringsvisning: forhåndsvisning i nettleseren, ferdig video fra serveren.
// Tider er i kildetid (sekunder i originalvideoen) med mindre navnet sier «out».

const $ = (sel, root = document) => root.querySelector(sel);
const TOL = 0.005;
const MIN_CLIP = 3;
const HOOK_SECONDS = 3.5;
const EMOJI_SECONDS = 1.6;
const EMOJIS = ["😂", "🔥", "😮", "🤯", "😍", "👀", "💯", "🙌", "💡", "😬", "🚀", "❤️", "👏", "🤔", "😱", "💰"];
const SENTENCE_END = /[.!?…]["')\]»”]*$/;
const MODE_HELP = {
  cut: "Click words to cut them out. Click again to bring them back.",
  text: "Click a word to fix the spelling. Press Enter to save.",
  color: "Pick a color, then click words to color them.",
  emoji: "Pick an emoji, then click the word where it should pop up.",
};

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { Accept: "application/json" }, ...options });
  let body = null;
  try { body = await res.json(); } catch { /* tomt svar */ }
  if (!res.ok) {
    const err = new Error(body?.error?.message || body?.detail || `Error ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return body;
}

const fmt = (s) => {
  s = Math.max(0, s);
  return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
};
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const hexToRgba = (hex, alpha) => {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
};

/* --------------------------------------------------------------- Tilstand */

const params = new URLSearchParams(location.search);
const jobId = params.get("id") || "";
const clipIndex = Number(params.get("clip"));
const jobUrl = `/job.html?id=${encodeURIComponent(jobId)}`;

const st = {
  data: null,
  start: 0,
  end: 0,
  removed: new Set(),
  text: [], // tekst per ord (rettet eller original)
  colors: new Map(), // ordindeks -> #hex
  emojis: new Map(), // ordindeks -> emoji
  colorsTouched: false,
  emojisTouched: false,
  style: "bold",
  position: "bottom",
  size: 1,
  hook: "",
  broll: true,
  cropX: null, // null = auto
  mode: "cut",
  swatch: null,
  emoji: EMOJIS[0],
  dirty: false,
};

let video;
let stage;
let cuts = [];
let cues = []; // [{start, end, words:[{i, out, outEnd}]}] i utdatatid
let keptWords = []; // [{i, out, outEnd}]

/* ---------------------------------------------------------- Tidsberegning */

// Samme regel som serveren: slettede ord blir kutt til midten av pausene rundt dem.
function computeCuts() {
  const words = st.data.words;
  const inside = [];
  words.forEach((w, i) => { if (w.end > st.start && w.start < st.end) inside.push(i); });
  const gone = inside.filter((i) => st.removed.has(i));
  const out = [];
  let k = 0;
  while (k < inside.length) {
    if (!st.removed.has(inside[k])) { k += 1; continue; }
    let j = k;
    while (j + 1 < inside.length && st.removed.has(inside[j + 1])) j += 1;
    const first = words[inside[k]];
    const last = words[inside[j]];
    const a = k > 0 ? (words[inside[k - 1]].end + first.start) / 2 : st.start;
    const b = j + 1 < inside.length ? (last.end + words[inside[j + 1]].start) / 2 : st.end;
    out.push([a, b]);
    k = j + 1;
  }
  cuts = gone.length ? out : [];
}

function segments() {
  const segs = [];
  let cur = st.start;
  for (const [a, b] of cuts) {
    if (a > cur) segs.push([cur, Math.min(a, st.end)]);
    cur = Math.max(cur, b);
  }
  if (cur < st.end) segs.push([cur, st.end]);
  return segs;
}

function outDuration() {
  return segments().reduce((sum, [a, b]) => sum + (b - a), 0);
}

// Kildetid -> utdatatid (null hvis tidspunktet er kuttet bort)
function toOut(t) {
  let acc = 0;
  for (const [a, b] of segments()) {
    if (t >= a && t < b) return acc + (t - a);
    if (t < a) return null;
    acc += b - a;
  }
  return null;
}

function inCut(t) {
  return cuts.find(([a, b]) => t >= a && t < b) || null;
}

/* ------------------------------------------------------------ Undertekster */

function currentStyle() {
  return st.data.styles[st.style];
}

function fits(tokens, maxChars, maxLines) {
  // Grådig linjebryting er nok for forhåndsvisningen.
  let lines = 1;
  let len = 0;
  for (const t of tokens) {
    const add = len ? len + 1 + t.length : t.length;
    if (add > maxChars && len) { lines += 1; len = t.length; } else len = add;
  }
  return lines <= maxLines;
}

function buildCues() {
  const s = currentStyle();
  const words = st.data.words;
  keptWords = [];
  words.forEach((w, i) => {
    if (st.removed.has(i)) return;
    const mid = (w.start + w.end) / 2;
    if (mid < st.start || mid > st.end) return;
    const out = toOut(Math.max(w.start, st.start));
    if (out === null) return;
    const outEnd = out + Math.min(w.end, st.end) - Math.max(w.start, st.start);
    keptWords.push({ i, out, outEnd });
  });
  const budget = s.max_chars_per_line * s.max_lines;
  const groups = [];
  let cur = [];
  for (const kw of keptWords) {
    if (cur.length) {
      const texts = cur.map((x) => st.text[x.i]);
      const length = texts.join(" ").length + 1 + st.text[kw.i].length;
      const prev = cur[cur.length - 1];
      if (
        length > budget ||
        !fits([...texts, st.text[kw.i]], s.max_chars_per_line, s.max_lines) ||
        kw.out - prev.outEnd > 0.8 ||
        kw.outEnd - cur[0].out > 3.5 ||
        SENTENCE_END.test(st.text[prev.i])
      ) {
        groups.push(cur);
        cur = [];
      }
    }
    cur.push(kw);
  }
  if (cur.length) groups.push(cur);
  cues = groups.map((g, n) => {
    const next = groups[n + 1];
    const last = g[g.length - 1];
    const hold = next ? Math.min(0.35, Math.max(0, next[0].out - last.outEnd)) : 0.35;
    return { start: g[0].out, end: last.outEnd + hold, words: g };
  });
}

function applyCaptionLook() {
  const s = currentStyle();
  const box = $("#stage-caption");
  const h = stage.clientHeight;
  const size = s.font_size * st.size * h;
  box.style.fontSize = `${size}px`;
  box.style.fontWeight = s.bold ? "800" : "500";
  box.style.textTransform = s.uppercase ? "uppercase" : "none";
  box.style.color = s.primary;
  const outline = Math.max(1, s.outline * h);
  if (s.border_style === 3) {
    box.style.webkitTextStroke = "0";
    box.style.textShadow = "none";
    box.classList.add("boxed");
    box.style.setProperty("--cap-bg", hexToRgba(s.back_color, 1 - s.back_alpha / 255));
  } else {
    box.classList.remove("boxed");
    box.style.webkitTextStroke = `${outline * 1.6}px ${s.outline_color}`;
    box.style.paintOrder = "stroke fill";
    box.style.textShadow = `0 ${outline}px ${outline * 1.5}px ${hexToRgba(s.back_color, 0.5)}`;
  }
  box.style.top = "";
  box.style.bottom = "";
  box.style.transform = "";
  if (st.position === "top") {
    box.style.top = `${(st.hook ? 0.16 : 0.1) * h}px`;
  } else if (st.position === "middle") {
    box.style.top = "50%";
    box.style.transform = "translateY(-50%)";
  } else {
    box.style.bottom = `${s.margin_v * h}px`;
  }
  const hook = $("#stage-hook");
  hook.style.fontSize = `${0.042 * h}px`;
  hook.style.top = `${0.06 * h}px`;
}

function drawCaption(outT) {
  const box = $("#stage-caption");
  const s = currentStyle();
  const cue = cues.find((c) => outT >= c.start && outT < c.end);
  const key = cue ? `${cues.indexOf(cue)}:${cue.words.findIndex((w) => outT >= w.out && outT < w.outEnd)}` : "";
  if (box.dataset.key === key) return;
  box.dataset.key = key;
  box.replaceChildren();
  if (!cue) return;
  let active = -1;
  cue.words.forEach((w, n) => { if (outT >= w.out) active = n; });
  cue.words.forEach((w, n) => {
    const span = document.createElement("span");
    span.textContent = st.text[w.i];
    const fixed = st.colors.get(w.i);
    if (n === active && s.highlight !== "none") {
      span.style.color = fixed || s.highlight_color;
      if (s.highlight === "pop") span.classList.add("pop");
    } else if (fixed) {
      span.style.color = fixed;
    }
    box.append(span, " ");
  });
}

function drawOverlays(t, outT) {
  const hook = $("#stage-hook");
  hook.hidden = !st.hook || outT > HOOK_SECONDS;
  hook.textContent = st.hook;

  const emojiBox = $("#stage-emoji");
  let shown = null;
  for (const [i, e] of st.emojis) {
    const w = st.data.words[i];
    const o = toOut(w.start);
    if (o !== null && outT >= o && outT < o + EMOJI_SECONDS) shown = e;
  }
  emojiBox.hidden = !shown;
  if (shown) {
    emojiBox.textContent = shown;
    const h = stage.clientHeight;
    emojiBox.style.fontSize = `${0.07 * h}px`;
    const capRect = $("#stage-caption").getBoundingClientRect();
    const stageRect = stage.getBoundingClientRect();
    const top = st.position === "top"
      ? capRect.bottom - stageRect.top + 0.01 * h
      : capRect.top - stageRect.top - 0.1 * h;
    emojiBox.style.top = `${clamp(top, 0, h * 0.9)}px`;
  }

  const broll = $("#stage-broll");
  broll.hidden = !(st.broll && st.data.ai.broll.some((b) => t >= b.start && t < b.end));
}

/* ------------------------------------------------------------------ Utsnitt */

function cropCenter() {
  return st.cropX ?? st.data.crop.auto_x;
}

function layoutVideo() {
  const { source, crop } = st.data;
  const h = stage.clientHeight;
  const w = stage.clientWidth;
  if (!crop.can_reframe) {
    video.style.height = "100%";
    video.style.width = "100%";
    video.style.objectFit = "cover";
    video.style.transform = "";
    return;
  }
  const vw = h * (source.width / source.height);
  video.style.height = `${h}px`;
  video.style.width = `${vw}px`;
  const left = clamp(cropCenter() * vw - w / 2, 0, vw - w);
  video.style.transform = `translateX(${-left}px)`;
}

/* ---------------------------------------------------------------- Avspilling */

function srcTime() {
  return st.data.window[0] + (video.currentTime || 0);
}

function seekSrc(t) {
  video.currentTime = clamp(t - st.data.window[0], 0, st.data.window[1] - st.data.window[0]);
}

let raf = 0;
function tick() {
  const t = srcTime();
  if (!video.paused) {
    const cut = inCut(t);
    if (cut) seekSrc(cut[1] + 0.01);
    else if (t >= st.end || t < st.start - 0.25) {
      video.pause();
      seekSrc(st.start);
    }
  }
  const outT = toOut(t);
  drawCaption(outT ?? -1);
  drawOverlays(t, outT ?? -1);
  drawPlayhead(t);
  $("#ed-time").textContent = `${fmt(outT ?? 0)} / ${fmt(outDuration())}`;
  raf = requestAnimationFrame(tick);
}

function updatePlayButton() {
  const b = $("#ed-play");
  b.textContent = video.paused ? "▶ Play" : "❚❚ Pause";
  b.setAttribute("aria-label", video.paused ? "Play" : "Pause");
}

/* ----------------------------------------------------------------- Tidslinje */

function frac(t) {
  const [a, b] = st.data.window;
  return (t - a) / (b - a);
}

function timeAt(clientX) {
  const r = $("#trim-bar").getBoundingClientRect();
  const [a, b] = st.data.window;
  return a + clamp((clientX - r.left) / r.width, 0, 1) * (b - a);
}

function drawTrim() {
  const sel = $("#trim-sel");
  sel.style.left = `${frac(st.start) * 100}%`;
  sel.style.width = `${(frac(st.end) - frac(st.start)) * 100}%`;
  $("#trim-start").style.left = `${frac(st.start) * 100}%`;
  $("#trim-end").style.left = `${frac(st.end) * 100}%`;
  $("#trim-start").setAttribute("aria-valuetext", fmt(st.start));
  $("#trim-end").setAttribute("aria-valuetext", fmt(st.end));
  const box = $("#trim-cuts");
  box.replaceChildren(...cuts.map(([a, b]) => {
    const d = document.createElement("div");
    d.className = "trim-cut";
    d.style.left = `${frac(a) * 100}%`;
    d.style.width = `${(frac(b) - frac(a)) * 100}%`;
    return d;
  }));
  const ai = Math.abs(st.start - st.data.ai_start) < 0.01 && Math.abs(st.end - st.data.ai_end) < 0.01;
  $("#trim-info").textContent = `${fmt(outDuration())} long${ai ? " · AI pick" : ""}`;
}

function drawPlayhead(t) {
  $("#trim-playhead").style.left = `${clamp(frac(t), 0, 1) * 100}%`;
}

function setTrim(start, end) {
  const [a, b] = st.data.window;
  st.start = clamp(start, a, b - MIN_CLIP);
  st.end = clamp(end, st.start + MIN_CLIP, b);
  changed();
}

function setupTrim() {
  const drag = (which) => (e) => {
    e.preventDefault();
    const move = (ev) => {
      const t = timeAt(ev.clientX);
      if (which === "start") setTrim(Math.min(t, st.end - MIN_CLIP), st.end);
      else setTrim(st.start, Math.max(t, st.start + MIN_CLIP));
      seekSrc(which === "start" ? st.start : Math.max(st.start, st.end - 1.5));
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  for (const which of ["start", "end"]) {
    const el = $(`#trim-${which}`);
    el.setAttribute("role", "slider");
    el.addEventListener("pointerdown", drag(which));
    el.addEventListener("keydown", (e) => {
      const step = e.shiftKey ? 1 : 0.1;
      const d = e.key === "ArrowLeft" ? -step : e.key === "ArrowRight" ? step : 0;
      if (!d) return;
      e.preventDefault();
      if (which === "start") setTrim(st.start + d, st.end);
      else setTrim(st.start, st.end + d);
    });
  }
  $("#trim-bar").addEventListener("pointerdown", (e) => {
    if (e.target.closest(".trim-handle")) return;
    seekSrc(timeAt(e.clientX));
  });
  $("#set-start").addEventListener("click", () => setTrim(srcTime(), st.end));
  $("#set-end").addEventListener("click", () => setTrim(st.start, srcTime()));
  $("#reset-trim").addEventListener("click", () => setTrim(st.data.ai_start, st.data.ai_end));
}

/* --------------------------------------------------------------------- Ord */

function drawWords() {
  const box = $("#ed-words");
  box.replaceChildren();
  st.data.words.forEach((w, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "word";
    b.dataset.i = String(i);
    const outside = (w.start + w.end) / 2 < st.start || (w.start + w.end) / 2 > st.end;
    b.classList.toggle("outside", outside);
    b.classList.toggle("removed", st.removed.has(i));
    b.classList.toggle("fixed", st.text[i] !== w.original);
    b.setAttribute("aria-pressed", String(st.removed.has(i)));
    const color = st.colors.get(i);
    if (color) {
      b.classList.add("colored");
      b.style.setProperty("--word-color", color);
    }
    b.textContent = st.text[i];
    const emoji = st.emojis.get(i);
    if (emoji) {
      const tag = document.createElement("span");
      tag.className = "word-emoji";
      tag.textContent = emoji;
      b.append(tag);
    }
    if (outside) b.title = "Outside the clip – move start or end to include it";
    box.append(b, " ");
  });
}

function editWordText(btn, i) {
  const input = document.createElement("input");
  input.type = "text";
  input.className = "word-input";
  input.value = st.text[i];
  input.maxLength = 60;
  input.size = Math.max(3, st.text[i].length + 1);
  input.setAttribute("aria-label", `Fix the word “${st.text[i]}”`);
  btn.replaceWith(input);
  input.focus();
  input.select();
  let done = false;
  const finish = (save) => {
    if (done) return;
    done = true;
    const v = input.value.trim().replace(/\s+/g, " ");
    if (save && v) st.text[i] = v;
    changed();
  };
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); finish(true); }
    if (e.key === "Escape") { e.preventDefault(); finish(false); }
  });
  input.addEventListener("blur", () => finish(true));
}

function onWordClick(e) {
  const btn = e.target.closest(".word");
  if (!btn) return;
  const i = Number(btn.dataset.i);
  const w = st.data.words[i];
  if (st.mode === "cut") {
    if (st.removed.has(i)) st.removed.delete(i); else st.removed.add(i);
    const inside = st.data.words.filter((x, k) => !st.removed.has(k) && (x.start + x.end) / 2 >= st.start && (x.start + x.end) / 2 <= st.end);
    if (!inside.length) st.removed.delete(i);
  } else if (st.mode === "text") {
    editWordText(btn, i);
    return;
  } else if (st.mode === "color") {
    if (st.swatch) st.colors.set(i, st.swatch); else st.colors.delete(i);
    st.colorsTouched = true;
  } else if (st.mode === "emoji") {
    if (st.emoji && st.emojis.get(i) !== st.emoji) st.emojis.set(i, st.emoji); else st.emojis.delete(i);
    st.emojisTouched = true;
  }
  if (!st.removed.has(i)) seekSrc(Math.max(w.start, st.start));
  changed();
}

function setupModes() {
  document.querySelectorAll('input[name="mode"]').forEach((r) => {
    r.addEventListener("change", () => {
      st.mode = r.value;
      $("#mode-help").textContent = MODE_HELP[st.mode];
      $("#swatches").hidden = st.mode !== "color";
      $("#emoji-pick").hidden = st.mode !== "emoji";
    });
  });
  $("#mode-help").textContent = MODE_HELP.cut;

  const sw = $("#swatches");
  const choices = [...Object.entries(st.data.palette), ["none", null]];
  st.swatch = choices[0][1];
  for (const [name, hex] of choices) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "swatch" + (hex ? "" : " none");
    b.setAttribute("role", "radio");
    b.setAttribute("aria-label", hex ? name : "No color");
    if (hex) b.style.setProperty("--swatch", hex);
    else b.textContent = "✕";
    b.addEventListener("click", () => {
      st.swatch = hex;
      sw.querySelectorAll(".swatch").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
    });
    b.setAttribute("aria-checked", String(hex === st.swatch));
    sw.append(b);
  }

  const ep = $("#emoji-pick");
  for (const e of [...EMOJIS, null]) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "emoji-choice";
    b.setAttribute("role", "radio");
    b.textContent = e || "✕";
    b.setAttribute("aria-label", e ? `Emoji ${e}` : "Remove emoji");
    b.setAttribute("aria-checked", String(e === st.emoji));
    b.addEventListener("click", () => {
      st.emoji = e;
      ep.querySelectorAll(".emoji-choice").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
    });
    ep.append(b);
  }
}

/* ------------------------------------------------------------- Innstillinger */

function setupControls() {
  const radios = (name, key) => {
    document.querySelectorAll(`input[name="${name}"]`).forEach((r) => {
      r.checked = r.value === st[key];
      r.addEventListener("change", () => { st[key] = r.value; changed(); });
    });
  };
  radios("style", "style");
  radios("position", "position");

  const size = $("#ed-size");
  size.value = String(st.size);
  $("#ed-size-val").textContent = `${Math.round(st.size * 100)}%`;
  size.addEventListener("input", () => {
    st.size = Number(size.value);
    $("#ed-size-val").textContent = `${Math.round(st.size * 100)}%`;
    changed();
  });

  const hook = $("#ed-hook");
  hook.value = st.hook;
  hook.addEventListener("input", () => { st.hook = hook.value.replace(/\s+/g, " ").trimStart(); changed(); });
  hook.addEventListener("focus", () => { seekSrc(st.start); });

  const broll = $("#ed-broll");
  const n = st.data.ai.broll.length;
  broll.checked = st.broll;
  broll.disabled = n === 0;
  $("#broll-info").textContent = n ? `(${n} in this clip)` : "(none in this clip)";
  broll.addEventListener("change", () => { st.broll = broll.checked; changed(); });

  const frameBox = $("#sec-frame-box");
  frameBox.hidden = !st.data.crop.can_reframe;
  const auto = $("#ed-auto-frame");
  const frame = $("#ed-frame");
  const drag = $("#stage-drag");
  const syncFrame = () => {
    auto.checked = st.cropX === null;
    frame.disabled = st.cropX === null;
    frame.value = String(cropCenter());
    drag.hidden = !st.data.crop.can_reframe;
    layoutVideo();
  };
  auto.addEventListener("change", () => { st.cropX = auto.checked ? null : cropCenter(); syncFrame(); changed(); });
  frame.addEventListener("input", () => { st.cropX = Number(frame.value); syncFrame(); changed(); });
  drag.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const startX = e.clientX;
    const from = cropCenter();
    const vw = stage.clientHeight * (st.data.source.width / st.data.source.height);
    const move = (ev) => {
      st.cropX = clamp(from - (ev.clientX - startX) / vw, 0, 1);
      syncFrame();
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      changed();
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  });
  syncFrame();
}

/* ------------------------------------------------------------- Lagring */

function changed() {
  st.dirty = true;
  $("#ed-dirty").textContent = "Unsaved changes";
  computeCuts();
  buildCues();
  applyCaptionLook();
  layoutVideo();
  drawTrim();
  drawWords();
  $("#stage-caption").dataset.key = "";
}

function payload() {
  const body = {
    start: Math.round(st.start * 1000) / 1000,
    end: Math.round(st.end * 1000) / 1000,
    removed: [...st.removed].sort((a, b) => a - b),
    word_text: {},
    subtitle_style: st.style,
    position: st.position,
    size: st.size,
    broll: st.broll,
    crop_x: st.cropX,
    hook_title: st.hook.trim(),
  };
  st.data.words.forEach((w, i) => { if (st.text[i] !== w.original) body.word_text[i] = st.text[i]; });
  if (st.colorsTouched || st.data.edits.colors !== null) {
    body.colors = Object.fromEntries([...st.colors].map(([i, c]) => [i, c]));
  }
  if (st.emojisTouched || st.data.edits.emojis !== null) {
    body.emojis = [...st.emojis].map(([index, emoji]) => ({ index, emoji }));
  }
  return body;
}

async function save() {
  const btn = $("#ed-save");
  const err = $("#ed-save-error");
  err.hidden = true;
  btn.disabled = true;
  btn.textContent = "Saving …";
  try {
    await api(`/api/jobs/${jobId}/clips/${clipIndex}/editor`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload()),
    });
    st.dirty = false;
    location.href = `${jobUrl}#clip-${clipIndex}`;
  } catch (e) {
    err.textContent = e.message;
    err.hidden = false;
    btn.disabled = false;
    btn.textContent = "Save & make video";
  }
}

/* ---------------------------------------------------------------- Oppstart */

function loadState(data) {
  st.data = data;
  st.start = data.start;
  st.end = data.end;
  st.removed = new Set(data.removed);
  st.text = data.words.map((w) => w.text);
  st.style = data.subtitle_style;
  st.position = data.edits.position;
  st.size = data.edits.size;
  st.hook = data.edits.hook_title;
  st.broll = data.edits.broll;
  st.cropX = data.edits.crop_x;
  const indexAt = (t) => data.words.findIndex((w) => Math.abs(w.start - t) <= TOL);
  const colorSource = data.edits.colors
    ? Object.entries(data.edits.colors).map(([t, c]) => ({ t: Number(t), color: c }))
    : data.ai.highlights;
  for (const { t, color } of colorSource) {
    const i = indexAt(t);
    if (i >= 0 && color) st.colors.set(i, color);
  }
  const emojiSource = data.edits.emojis
    ? data.edits.emojis.map(([t, emoji]) => ({ t, emoji }))
    : data.ai.emojis;
  for (const { t, emoji } of emojiSource) {
    const i = indexAt(t);
    if (i >= 0) st.emojis.set(i, emoji);
  }
}

async function init() {
  $("#back-link").href = jobUrl;
  $("#ed-cancel").href = jobUrl;
  $("#ed-error-back").href = jobUrl;
  if (!/^[0-9a-f]{32}$/.test(jobId) || !Number.isInteger(clipIndex)) {
    $("#ed-loading").hidden = true;
    $("#ed-error").hidden = false;
    $("#ed-error-text").textContent = "The link is missing the job or clip.";
    return;
  }
  let data;
  try {
    data = await api(`/api/jobs/${jobId}/clips/${clipIndex}/editor`);
  } catch (e) {
    $("#ed-loading").hidden = true;
    $("#ed-error").hidden = false;
    $("#ed-error-text").textContent = e.message;
    return;
  }
  loadState(data);
  document.title = `Edit: ${data.title} – Snipt`;
  $("#ed-title").textContent = data.title;
  $("#ed-busy").hidden = data.status !== "rendering";
  $("#stage-mark").hidden = !data.watermark;
  $("#mark-note").hidden = !data.watermark;
  $("#mark-upgrade").hidden = !data.can_upgrade;
  $("#ed-loading").hidden = true;
  $("#editor").hidden = false;

  video = $("#ed-video");
  stage = $("#stage");
  video.src = data.preview_url;
  video.addEventListener("loadedmetadata", () => { seekSrc(st.start); layoutVideo(); });
  video.addEventListener("play", updatePlayButton);
  video.addEventListener("pause", updatePlayButton);
  $("#ed-play").addEventListener("click", () => {
    if (video.paused) {
      const t = srcTime();
      if (t < st.start || t >= st.end - 0.05) seekSrc(st.start);
      video.play().catch(() => {});
    } else video.pause();
  });
  stage.addEventListener("keydown", (e) => {
    if (e.key === " ") { e.preventDefault(); $("#ed-play").click(); }
  });

  setupTrim();
  setupModes();
  setupControls();
  $("#ed-words").addEventListener("click", onWordClick);
  $("#ed-save").addEventListener("click", save);
  window.addEventListener("resize", () => { applyCaptionLook(); layoutVideo(); });
  window.addEventListener("beforeunload", (e) => { if (st.dirty) e.preventDefault(); });

  changed();
  st.dirty = false;
  $("#ed-dirty").textContent = "";
  raf = requestAnimationFrame(tick);
}

init();
