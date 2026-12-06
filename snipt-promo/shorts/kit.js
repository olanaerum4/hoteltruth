// Shared helpers for the Snipt promo videos. Every visual is a pure function of t.
window.K = (() => {
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const lin = (t, a, b) => clamp((t - a) / (b - a));
  const eo = (x) => 1 - Math.pow(1 - x, 3);
  const eio = (x) => (x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
  const back = (x) => { const c = 1.70158, d = c + 1; return 1 + d * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
  const mix = (a, b, p) => a + (b - a) * p;
  const $ = (id) => document.getElementById(id);

  // keyframe track: [[t, ...values]] -> eased interpolation
  function track(keys, t, ease = eio) {
    if (t <= keys[0][0]) return keys[0].slice(1);
    for (let i = 0; i < keys.length - 1; i++) {
      const a = keys[i], b = keys[i + 1];
      if (t <= b[0]) { const p = ease(lin(t, a[0], b[0])); return a.slice(1).map((v, j) => mix(v, b[j + 1], p)); }
    }
    return keys[keys.length - 1].slice(1);
  }

  // Cursor
  function cursor(parent) {
    const c = document.createElement("div");
    c.className = "k-cursor";
    c.innerHTML = '<div class="k-ring"></div><svg width="44" height="52" viewBox="0 0 22 26"><path d="M2 2 L2 21 L7 16.5 L10.5 24 L14 22.5 L10.6 15.2 L17.5 15 Z" fill="#fff" stroke="#1d1534" stroke-width="2" stroke-linejoin="round"/></svg>';
    parent.appendChild(c);
    return c;
  }
  // path: [[t,x,y]], clicks: [t,...]
  function moveCursor(c, t, path, clicks = [], show = [0, 1e9]) {
    const [x, y] = track(path, t);
    let press = 0, ring = 0, ro = 0;
    clicks.forEach((ct) => {
      const d = t - ct;
      if (d >= -0.08 && d < 0.12) press = 1 - Math.abs(d - 0.02) / 0.1;
      if (d >= 0 && d < 0.45) { ring = eo(d / 0.45); ro = 1 - d / 0.45; }
    });
    c.style.transform = `translate(${x}px,${y}px)`;
    c.querySelector("svg").style.transform = `scale(${1 - 0.18 * clamp(press)})`;
    const r = c.querySelector(".k-ring");
    r.style.transform = `translate(-50%,-50%) scale(${0.3 + ring * 1.2})`;
    r.style.opacity = ro;
    c.style.opacity = Math.min(lin(t, show[0], show[0] + 0.2), 1 - lin(t, show[1] - 0.2, show[1]));
  }

  // Illustrated vertical clip: tint background, speaker, caption
  function clipArt(el, tint = "#ff5ca8") {
    el.classList.add("k-clip");
    el.style.setProperty("--tint", tint);
    el.innerHTML = '<div class="k-bg"></div><div class="k-spk"><div class="k-head"></div><div class="k-body"></div><div class="k-mic"></div></div><div class="k-emoji"></div><div class="k-cap"></div>';
    return el;
  }
  // style: bold | clean | karaoke ; words: array ; active: index of spoken word
  function caption(el, words, active, style = "bold", pop = 0) {
    const cap = el.querySelector(".k-cap");
    cap.className = "k-cap k-" + style;
    const html = words.map((w, i) => {
      const on = i === active;
      const key = /\*$/.test(w);
      const txt = w.replace(/\*$/, "");
      if (style === "clean") return `<span>${txt}</span>`;
      if (style === "karaoke") return `<span class="${on ? "hl" : ""}">${txt}</span>`;
      return `<span class="${key ? "key" : ""}" style="transform:scale(${on ? 1 + 0.18 * pop : 1})">${txt}</span>`;
    }).join(" ");
    cap.innerHTML = style === "clean" ? `<div class="box">${html}</div>` : html;
  }
  function speakerBob(el, t, k = 1) {
    const s = el.querySelector(".k-spk");
    s.style.transform = `translateY(${Math.sin(t * 7.3) * 3 * k}px) rotate(${Math.sin(t * 2.1) * 1.2 * k}deg)`;
  }
  // caption timeline: groups of words, each word lasting wd seconds
  function captionAt(el, groups, t, t0, wd, style, loop = true) {
    const flat = []; groups.forEach((g, gi) => g.forEach((w, wi) => flat.push([gi, wi])));
    let n = Math.floor((t - t0) / wd);
    if (n < 0) { caption(el, [], -1, style); return; }
    if (loop) n = n % flat.length; else n = Math.min(n, flat.length - 1);
    const [gi, wi] = flat[n];
    const pop = 1 - lin(t - t0 - n * wd, 0, 0.18);
    caption(el, groups[gi], wi, style, pop);
    return groups[gi][wi];
  }

  // Closer scene (dark): logo, tagline, CTA, sticker
  function closer(parent, tagline, cta, sticker) {
    const s = document.createElement("div");
    s.className = "k-closer";
    s.innerHTML = `<div class="k-cin"><div class="k-logo"><span class="k-cut"></span>snipt</div><h1 class="k-tag">${tagline}</h1><div class="k-cta">${cta}</div></div><div class="k-sticker">${sticker}</div>`;
    parent.appendChild(s);
    return s;
  }
  function closerAt(s, t, t0) {
    if (t < t0) { s.style.opacity = 0; return; }
    s.style.opacity = 1;
    s.style.clipPath = `circle(${eo(lin(t, t0, t0 + 0.4)) * 130}% at 50% 50%)`;
    const q = (sel) => s.querySelector(sel);
    const k = back(lin(t, t0 + 0.2, t0 + 0.6));
    q(".k-logo").style.transform = `scale(${k})`; q(".k-logo").style.opacity = lin(t, t0 + 0.2, t0 + 0.28);
    q(".k-cut").style.transform = `rotate(${mix(-30, -8, back(lin(t, t0 + 0.25, t0 + 0.7)))}deg)`;
    q(".k-tag").style.opacity = lin(t, t0 + 0.5, t0 + 0.75); q(".k-tag").style.transform = `translateY(${(1 - back(lin(t, t0 + 0.5, t0 + 0.85))) * 40}px)`;
    q(".k-cta").style.opacity = lin(t, t0 + 0.85, t0 + 0.95); q(".k-cta").style.transform = `scale(${back(lin(t, t0 + 0.85, t0 + 1.2))})`;
    q(".k-sticker").style.opacity = lin(t, t0 + 1.1, t0 + 1.2); q(".k-sticker").style.transform = `rotate(8deg) scale(${back(lin(t, t0 + 1.1, t0 + 1.4))})`;
  }

  // floating decor dots
  function decor(parent) {
    const dots = [[90, 90, 54, "var(--pink)"], [1800, 120, 40, "var(--sun)"], [1770, 950, 64, "var(--lime)"], [100, 960, 36, "var(--sky)"]];
    return dots.map(([x, y, s, c], i) => {
      const d = document.createElement("div");
      d.className = "k-dot"; Object.assign(d.style, { left: x + "px", top: y + "px", width: s + "px", height: s + "px", background: c });
      parent.appendChild(d); return d;
    });
  }
  function decorAt(ds, t) { ds.forEach((d, i) => { d.style.transform = `translate(${Math.sin(t * 1.3 + i) * 12}px,${Math.cos(t + i * 2) * 12}px) scale(${eo(lin(t, 0.05 + i * 0.06, 0.45 + i * 0.06))})`; }); }

  return { clamp, lin, eo, eio, back, mix, $, track, cursor, moveCursor, clipArt, caption, captionAt, speakerBob, closer, closerAt, decor, decorAt };
})();
