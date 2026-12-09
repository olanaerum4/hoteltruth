// Snipt frontend – no build step, no dependencies.
import { initAnalytics, track } from "/analytics.js";

const STEP_LABELS = {
  queued: "Queued",
  download: "Fetching video",
  probe: "Checking video",
  extract_audio: "Extracting audio",
  transcribe: "Transcribing",
  select: "Picking moments",
  enrich: "Emojis & B-roll",
  render: "Making clips",
  done: "Done",
};
const STATUS_TEXT = {
  queued: "Waiting in queue …",
  download: "Downloading the video …",
  probe: "Checking that the video can be used …",
  extract_audio: "Extracting the audio track …",
  transcribe: "Transcribing speech with timestamps – this usually takes longest …",
  select: "The AI editor is looking for the best moments …",
  enrich: "Adding colors, emojis and B-roll …",
  render: "Cutting, cropping and burning in captions …",
  done: "Done!",
};
const STYLE_NAMES = { bold: "Bold", clean: "Clean", karaoke: "Karaoke" };
const TERMINAL = new Set(["succeeded", "failed", "expired"]);

const $ = (sel, root = document) => root.querySelector(sel);

function errorMessage(body, fallback) {
  return body?.error?.message || body?.detail || fallback;
}

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { Accept: "application/json" }, ...options });
  let body = null;
  try { body = await res.json(); } catch { /* tomt svar */ }
  if (!res.ok) {
    const err = new Error(errorMessage(body, `Error ${res.status}`));
    err.status = res.status;
    throw err;
  }
  return body;
}

let configPromise = null;
let mePromise = null;
const getConfig = () =>
  (configPromise ??= api("/api/config").then((cfg) => {
    initAnalytics(cfg);
    return cfg;
  }));
// null = ikke innlogget (eller kontoer er av)
const getMe = () => (mePromise ??= getConfig().then((cfg) => (cfg.accounts ? api("/api/me").catch(() => null) : null)));

function postJSON(path, body) {
  return api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

function formatDuration(sec) {
  const s = Math.round(sec);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/* ---------------------------------------------------------------- Landing page */

function initLanding() {
  const form = $("#job-form");
  const urlInput = $("#source");
  const fileInput = $("#file");
  const dropzone = $("#dropzone");
  const chip = $("#file-chip");
  const errorBox = $("#form-error");
  const submit = $("#submit");
  let file = null;
  let maxBytes = 2048 * 1024 * 1024;

  let needsLogin = false;
  getConfig().then(async (cfg) => {
    const me = cfg.accounts ? await getMe() : null;
    renderPlans(cfg, me);
    renderExamples(cfg.examples);
    if (cfg.accounts) {
      needsLogin = !me;
      showQuota(cfg, me);
      if (me && !me.plan.visual_mode) {
        $("#visual-pro").hidden = false;
        $("#visual").disabled = true;
      }
    }
    maxBytes = cfg.max_upload_mb * 1024 * 1024;
    $("#max-mb").textContent = cfg.max_upload_mb;
    const def = form.querySelector(`input[name=subtitle_style][value="${cfg.default_subtitle_style}"]`);
    if (def) def.checked = true;
    if (cfg.visual_mode) {
      $("#visual-option").hidden = false;
      $("#visual-max").textContent = cfg.visual_max_minutes;
    }
  }).catch((err) => {
    hidePricing();
    // Ingen backend (f.eks. bare frontenden er publisert): vis «kommer snart».
    if (err.status === undefined || err.status === 404 || err.status >= 500) {
      $("#offline").hidden = false;
      form.querySelectorAll("input, button").forEach((el) => { el.disabled = true; });
    }
  });

  const showError = (msg) => {
    errorBox.textContent = msg;
    errorBox.hidden = !msg;
    if (msg) errorBox.focus?.();
  };

  const setFile = (f) => {
    file = f;
    chip.hidden = !f;
    urlInput.disabled = !!f;
    urlInput.value = f ? "" : urlInput.value;
    $("#file-name").textContent = f ? `${f.name} (${(f.size / 1024 / 1024).toFixed(1)} MB)` : "";
    showError("");
  };

  $("#pick-file").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => setFile(fileInput.files[0] || null));
  $("#clear-file").addEventListener("click", () => { fileInput.value = ""; setFile(null); urlInput.focus(); });

  ["dragenter", "dragover"].forEach((ev) => dropzone.addEventListener(ev, (e) => {
    e.preventDefault();
    dropzone.classList.add("dragging");
  }));
  ["dragleave", "drop"].forEach((ev) => dropzone.addEventListener(ev, (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragging");
  }));
  dropzone.addEventListener("drop", (e) => {
    const f = e.dataTransfer?.files?.[0];
    if (f) setFile(f);
  });

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    showError("");
    const url = urlInput.value.trim();
    if (!file && !url) return showError("Paste a link or choose a video file.");
    if (!file && !/^https?:\/\//i.test(url)) return showError("The link must start with http:// or https://.");
    if (file && file.size > maxBytes) return showError(`The file is too large (max ${Math.round(maxBytes / 1024 / 1024)} MB).`);
    if (file && file.type && !file.type.startsWith("video/")) return showError("That file doesn't look like a video.");
    if (!$("#rights").checked) return showError("Please confirm that you have the rights to this video.");
    if (needsLogin) {
      location.href = "/login.html?signup=1&next=" + encodeURIComponent("/#lag");
      return;
    }

    const data = new FormData();
    if (file) data.append("file", file); else data.append("url", url);
    data.append("rights_confirmed", "true");
    data.append("subtitle_style", form.querySelector("input[name=subtitle_style]:checked").value);
    if ($("#visual")?.checked) data.append("visual_mode", "true");

    submit.disabled = true;
    submit.textContent = file ? "Uploading …" : "Starting …";
    const progress = $("#upload-progress");
    const bar = $("#upload-bar");
    const text = $("#upload-text");

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/jobs");
    xhr.setRequestHeader("Accept", "application/json");
    if (file) {
      progress.hidden = false;
      xhr.upload.addEventListener("progress", (ev) => {
        if (!ev.lengthComputable) return;
        const pct = Math.round((ev.loaded / ev.total) * 100);
        bar.value = pct;
        text.textContent = pct < 100 ? `${pct}%` : "Checking the file …";
      });
    }
    xhr.addEventListener("load", () => {
      let body = null;
      try { body = JSON.parse(xhr.responseText); } catch { /* ignorer */ }
      if (xhr.status >= 200 && xhr.status < 300 && body?.id) {
        track("Video submitted");
        window.location.href = `/job.html?id=${encodeURIComponent(body.id)}`;
        return;
      }
      reset();
      if (xhr.status === 401) {
        location.href = "/login.html?next=" + encodeURIComponent("/#lag");
        return;
      }
      showError(errorMessage(body, xhr.status === 429 ? "Too many jobs. Please try again later." : "Something went wrong. Please try again."));
    });
    xhr.addEventListener("error", () => { reset(); showError("Couldn't reach the server. Check your connection and try again."); });
    xhr.send(data);

    function reset() {
      submit.disabled = false;
      submit.textContent = "Make shorts";
      progress.hidden = true;
      bar.value = 0;
    }
  });
}

function showQuota(cfg, me) {
  const line = $("#quota-line");
  if (!line) return;
  line.hidden = false;
  if (!me) {
    line.innerHTML = `Free to start: ${cfg.plans[0].monthly_minutes} minutes of video a month. <a href="/login.html?signup=1">Create an account</a> or <a href="/login.html">log in</a>.`;
    $("#submit").textContent = "Sign up and make shorts";
    return;
  }
  const left = Math.floor(me.minutes_left);
  line.textContent = `${left} of ${me.total_minutes} minutes left (${me.plan.label}).`;
  if (left <= 0) {
    const a = document.createElement("a");
    a.href = "/account.html";
    a.textContent = me.can_upgrade
      ? " Upgrade for more"
      : me.can_buy_minutes
        ? " Add more minutes"
        : " See your account";
    line.append(a);
  }
}

function hidePricing() {
  for (const id of ["#pricing", "#nav-pricing"]) {
    const el = $(id);
    if (el) el.hidden = true;
  }
}

/* Ekte eksempelklipp i telefonene på forsiden (web/examples/*.mp4). */
function renderExamples(urls) {
  const frames = document.querySelectorAll("#frames .frame");
  if (!urls?.length || !frames.length) return;
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  urls.slice(0, frames.length).forEach((url, i) => {
    const v = document.createElement("video");
    v.className = "frame-video";
    v.src = url;
    v.muted = true;
    v.loop = true;
    v.playsInline = true;
    v.preload = "metadata";
    v.autoplay = !still;
    v.setAttribute("aria-hidden", "true");
    v.addEventListener("loadeddata", () => frames[i].classList.add("has-video"), { once: true });
    frames[i].prepend(v);
  });
}

function renderPlans(cfg, me) {
  const box = $("#plans");
  if (!box) return;
  if (!cfg.plans?.length) {
    hidePricing();
    return;
  }
  const hint = $("#why-price");
  const pro = cfg.plans.find((p) => p.name === "pro");
  if (hint && pro) hint.textContent = `Pro is ${pro.price_label} for ${pro.monthly_minutes} minutes.`;
  box.textContent = "";
  for (const plan of cfg.plans) {
    const card = document.createElement("div");
    card.className = "card" + (plan.name === "pro" ? " featured" : "");
    const features = [
      `${plan.monthly_minutes} minutes of video a month`,
      `Videos up to ${plan.max_video_minutes} minutes`,
      "Captions, emojis, colors and B-roll",
      "Full clip editor: trim, text, captions, framing",
    ];
    if (cfg.watermark_free_plan) {
      features.push(plan.name === "free" ? "Small \"snipt\" mark on clips" : "No watermark");
    }
    if (plan.visual_mode) features.push("Visual mode for gaming and vlogs");
    if (plan.priority_queue) features.push("Priority queue: your videos go first");
    if (plan.max_active_jobs > 1) features.push(`${plan.max_active_jobs} videos at the same time`);
    if (plan.name !== "free" && cfg.topup) {
      features.push(`Need more? +${cfg.topup.minutes} minutes for ${cfg.topup.price_label}`);
    }
    card.innerHTML = `<h3></h3><p class="price"></p><ul></ul>`;
    card.querySelector("h3").textContent = plan.label;
    const price = card.querySelector(".price");
    if (plan.regular_price_label) {
      const offer = document.createElement("span");
      offer.className = "offer";
      offer.textContent = "Launch offer";
      const was = document.createElement("s");
      was.className = "was";
      was.textContent = plan.regular_price_label.replace(/\s*\/.*$/, "");
      price.append(offer, was, " ", plan.price_label);
    } else {
      price.textContent = plan.price_label;
    }
    const ul = card.querySelector("ul");
    for (const f of features) {
      const li = document.createElement("li");
      li.textContent = f;
      ul.append(li);
    }
    const a = document.createElement("a");
    a.className = "btn " + (plan.name === "pro" ? "primary" : "secondary");
    if (plan.name !== "free" && !cfg.billing) {
      const soon = document.createElement("span");
      soon.className = "btn secondary soon";
      soon.setAttribute("aria-disabled", "true");
      soon.textContent = "Coming soon";
      card.append(soon);
      box.append(card);
      continue;
    }
    if (plan.name !== "free") {
      a.href = me ? "/account.html" : "/login.html?signup=1&next=" + encodeURIComponent("/account.html");
      a.textContent = me?.plan.name === plan.name ? "Your plan" : `Go ${plan.label}`;
    } else if (!cfg.accounts) {
      a.href = "#lag";
      a.textContent = "Make shorts";
    } else {
      a.href = me ? "/#lag" : "/login.html?signup=1";
      a.textContent = me ? "Make shorts" : "Start free";
    }
    card.append(a);
    box.append(card);
  }
}

/* Kontolenke i toppen på alle sider */
async function initNav() {
  const link = $("#nav-account");
  if (!link) return;
  const cfg = await getConfig().catch(() => null);
  if (!cfg?.accounts) return;
  const me = await getMe();
  link.hidden = false;
  if (me) {
    link.href = "/account.html";
    link.textContent = "Account";
  } else {
    link.href = "/login.html?next=" + encodeURIComponent(location.pathname + location.search);
    link.textContent = "Log in";
  }
}

/* ---------------------------------------------------------------- Login */

function safeNext() {
  const next = new URLSearchParams(location.search).get("next") || "/account.html";
  // bare lokale stier, aldri //andre-sider.no
  return next.startsWith("/") && !next.startsWith("//") ? next : "/account.html";
}

function initLogin() {
  const form = $("#auth-form");
  const err = $("#auth-error");
  let mode = new URLSearchParams(location.search).has("signup") ? "signup" : "login";

  getMe().then((me) => { if (me) location.replace(safeNext()); });

  const params = new URLSearchParams(location.search);
  getConfig().then((cfg) => {
    if (!cfg || !cfg.google_login) return;
    $("#google-btn").href = "/api/auth/google?next=" + encodeURIComponent(safeNext());
    $("#google-box").hidden = false;
  }).catch(() => {});

  function setMode(m) {
    mode = m;
    const signup = m === "signup";
    $("#tab-login").setAttribute("aria-selected", String(!signup));
    $("#tab-signup").setAttribute("aria-selected", String(signup));
    $("#auth-title").textContent = signup ? "Create your account" : "Welcome back";
    $("#auth-lead").textContent = signup
      ? "Free to start. No card needed."
      : "Log in to make shorts and see your videos.";
    $("#auth-submit").textContent = signup ? "Create account" : "Log in";
    $("#password").autocomplete = signup ? "new-password" : "current-password";
    $("#pw-help").hidden = !signup;
    $("#signup-terms").hidden = !signup;
    $("#forgot-link").hidden = signup;
    err.hidden = true;
  }
  $("#tab-login").addEventListener("click", () => setMode("login"));
  $("#tab-signup").addEventListener("click", () => setMode("signup"));
  setMode(mode);
  if (params.get("error") === "google") {
    err.textContent = "Couldn't log in with Google. Try again, or use your email.";
    err.hidden = false;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    err.hidden = true;
    const email = $("#email").value.trim();
    const password = $("#password").value;
    if (!email || !password) {
      err.textContent = "Enter your email and password.";
      err.hidden = false;
      return;
    }
    const btn = $("#auth-submit");
    btn.disabled = true;
    try {
      await postJSON(mode === "signup" ? "/api/auth/register" : "/api/auth/login", { email, password });
      if (mode === "signup") track("Signup", { method: "email" });
      location.href = safeNext();
    } catch (ex) {
      err.textContent = ex.message;
      err.hidden = false;
      err.focus();
      btn.disabled = false;
    }
  });
}

function initReset() {
  const token = new URLSearchParams(location.search).get("token");
  const msg = $("#reset-msg");
  const show = (text, ok) => {
    msg.textContent = text;
    msg.className = "alert " + (ok ? "ok" : "error");
    msg.hidden = false;
    msg.focus();
  };
  if (token) {
    $("#forgot-form").hidden = true;
    $("#reset-form").hidden = false;
  }
  $("#forgot-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const r = await postJSON("/api/auth/forgot", { email: $("#forgot-email").value.trim() });
      show(r.message, true);
    } catch (ex) {
      show(ex.message, false);
    }
  });
  $("#reset-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await postJSON("/api/auth/reset", { token, password: $("#new-password").value });
      location.href = "/account.html";
    } catch (ex) {
      show(ex.message, false);
    }
  });
}

/* ---------------------------------------------------------------- Account */

async function initAccount() {
  const me = await getMe();
  if (!me) {
    location.replace("/login.html?next=/account.html");
    return;
  }
  $("#account-loading").hidden = true;
  $("#account").hidden = false;
  const params = new URLSearchParams(location.search);
  if (params.has("upgraded")) {
    $("#upgraded").hidden = false;
    track("Upgraded", { plan: me.plan.name });
  }
  if (params.has("topup")) {
    $("#topped-up").hidden = false;
    track("Minutes bought");
  }

  $("#acc-email").textContent = me.email;
  $("#acc-plan").textContent = me.plan.label;
  if (me.subscription_status && me.subscription_status !== "active") {
    const badge = $("#acc-status");
    badge.hidden = false;
    badge.textContent = me.subscription_status.replace("_", " ");
  }
  const used = Math.min(me.used_minutes, me.total_minutes);
  const pct = me.total_minutes ? (used / me.total_minutes) * 100 : 100;
  $("#usage-fill").style.width = `${pct}%`;
  $("#usage-bar").classList.toggle("full", me.minutes_left <= 0);
  $("#usage-bar").setAttribute("aria-valuemax", String(me.total_minutes));
  $("#usage-bar").setAttribute("aria-valuenow", String(Math.round(used)));
  $("#acc-used").textContent = Math.round(me.used_minutes);
  $("#acc-total").textContent = me.total_minutes;
  const day = (iso) => new Date(iso).toLocaleDateString();
  if (me.extra_minutes > 0) {
    const expires = me.extra_expires_at ? `, ${Math.floor(me.extra_minutes_left)} left until ${day(me.extra_expires_at)}` : "";
    $("#acc-extra").textContent = ` (incl. ${me.extra_minutes} extra${expires})`;
  }
  $("#acc-max").textContent = me.plan.max_video_minutes;
  if (me.renews_at) {
    $("#acc-reset").textContent = `plan minutes reset ${day(me.renews_at)}`;
  }

  const billingError = $("#billing-error");
  const go = (path, btn, body) => async () => {
    btn.disabled = true;
    billingError.hidden = true;
    try {
      const { url } = await postJSON(path, body);
      location.href = url;
    } catch (ex) {
      billingError.textContent = ex.message;
      billingError.hidden = false;
      btn.disabled = false;
    }
  };
  const up = $("#upgrade");
  const studio = $("#upgrade-studio");
  const manage = $("#manage");
  const topup = $("#buy-minutes");
  up.hidden = !me.upgrade_options.includes("pro");
  studio.hidden = !me.upgrade_options.includes("studio");
  manage.hidden = !me.can_manage_billing;
  topup.hidden = !me.can_buy_minutes;
  // Betalingen skjer i Stripes innebygde skjema på /checkout.html.
  const pay = (what) => () => { location.href = "/checkout.html?buy=" + what; };
  up.addEventListener("click", pay("pro"));
  studio.addEventListener("click", pay("studio"));
  topup.addEventListener("click", pay("topup"));
  if (me.can_buy_minutes) {
    getConfig()
      .then((cfg) => {
        if (cfg.topup) topup.textContent = `+${cfg.topup.minutes} minutes · ${cfg.topup.price_label}`;
      })
      .catch(() => {});
  }
  if (me.upgrade_options.length) {
    getConfig()
      .then((cfg) => {
        for (const p of cfg.plans) {
          if (p.name === "pro") up.textContent = `Go Pro · ${p.price_label}`;
          if (p.name === "studio") studio.textContent = `Go Studio · ${p.price_label}`;
        }
      })
      .catch(() => {});
  }
  manage.addEventListener("click", go("/api/billing/portal", manage));

  if (!me.has_password) {
    // Google-konto uten passord: bekreft med e-postadressen.
    $("label[for=delete-password]").textContent = "Type your email address to confirm";
    const field = $("#delete-password");
    field.type = "email";
    field.autocomplete = "off";
  }

  $("#logout").addEventListener("click", async () => {
    await postJSON("/api/auth/logout").catch(() => {});
    location.href = "/";
  });

  $("#delete-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const box = $("#delete-error");
    box.hidden = true;
    try {
      await postJSON("/api/me/delete", { password: $("#delete-password").value });
      location.href = "/";
    } catch (ex) {
      box.textContent = ex.message;
      box.hidden = false;
    }
  });

  const jobs = await api("/api/me/jobs").catch(() => []);
  const list = $("#job-list");
  $("#no-jobs").hidden = jobs.length > 0;
  for (const job of jobs) {
    const li = document.createElement("li");
    const a = document.createElement("a");
    a.href = `/job.html?id=${encodeURIComponent(job.id)}`;
    const title = document.createElement("span");
    title.textContent = job.title || job.source || "Video";
    const meta = document.createElement("span");
    meta.className = "meta";
    const when = new Date(job.created_at).toLocaleDateString();
    const status = job.status === "succeeded" ? `${job.clips.length} clips` : job.status;
    meta.textContent = `${when} · ${status}`;
    a.append(title, meta);
    li.append(a);
    list.append(li);
  }
}

/* ---------------------------------------------------------------- Job page */

let creditsLoaded = false;
function showCredits() {
  if (creditsLoaded) return;
  creditsLoaded = true;
  api("/api/config").then((cfg) => {
    const c = cfg.broll_credit;
    const el = document.getElementById("credits");
    if (!c || !el) return;
    el.textContent = "B-roll videos may come from ";
    const a = document.createElement("a");
    a.href = c.url;
    a.rel = "noopener";
    a.target = "_blank";
    a.textContent = c.name;
    el.append(a, ".");
    el.hidden = false;
  }).catch(() => {});
}

function initJob() {
  const id = new URLSearchParams(location.search).get("id");
  const clipState = new Map(); // indeks -> {el, version}
  let timer = null;
  let failures = 0;

  if (!id || !/^[0-9a-f]{32}$/.test(id)) return showNotFound();

  function showNotFound() {
    $("#loading").hidden = true;
    $("#not-found").hidden = false;
    getMe().then((me) => getConfig().then((cfg) => {
      if (cfg.accounts && !me) $("#login-hint").hidden = false;
    })).catch(() => {});
  }

  async function poll() {
    try {
      const job = await api(`/api/jobs/${id}`);
      failures = 0;
      render(job);
      const busy = !TERMINAL.has(job.status) || job.clips.some((c) => c.status === "rendering" || c.status === "pending");
      if (busy) schedule(job.status === "queued" ? 3000 : 2000);
    } catch (err) {
      if (err.status === 404) return showNotFound();
      failures += 1;
      $("#status-text").textContent = "Lost connection to the server – retrying …";
      schedule(Math.min(15000, 2000 * 2 ** failures));
    }
  }

  function schedule(ms) {
    clearTimeout(timer);
    timer = setTimeout(poll, document.hidden ? Math.max(ms, 8000) : ms);
  }

  function render(job) {
    $("#loading").hidden = true;
    $("#job").hidden = false;
    document.title = `${job.title || "Job"} – Snipt`;
    $("#job-title").textContent = job.title || (job.status === "succeeded" ? "Your shorts are ready" : "Processing video");
    $("#job-source").textContent = job.source ? `Source: ${job.source}` : "";

    const badge = $("#job-badge");
    badge.className = `badge ${job.status}`;
    badge.textContent = { queued: "Queued", running: "Working", succeeded: "Done", failed: "Failed", expired: "Deleted" }[job.status] || job.status;

    const pct = Math.round(job.progress * 100);
    $("#progress-fill").style.width = `${pct}%`;
    $("#progressbar").setAttribute("aria-valuenow", String(pct));
    $("#progress-pct").textContent = `${pct}%`;

    const failed = job.status === "failed" || job.status === "expired";
    const step = job.step || "queued";
    $("#status-text").textContent = failed ? "Stopped." : (job.status === "succeeded" ? STATUS_TEXT.done : STATUS_TEXT[step] || "Working …");
    renderSteps(job.steps, step, job.status);
    $("#progress-card").hidden = job.status === "succeeded";

    $("#job-error").hidden = !failed;
    if (failed) $("#job-error-text").textContent = job.error?.message || "Unknown error.";
    const warning = $("#job-warning");
    warning.hidden = !(job.status === "succeeded" && job.error);
    warning.textContent = job.error?.message || "";

    $("#results").hidden = job.clips.length === 0 && job.status !== "succeeded";
    $("#results-empty").hidden = job.clips.length > 0;
    showCredits();
    job.clips.forEach((clip) => renderClip(job, clip));
  }

  function renderSteps(steps, current, status) {
    const list = $("#steps");
    const idx = steps.indexOf(current);
    list.replaceChildren(...steps.filter((s) => s !== "queued").map((s) => {
      const li = document.createElement("li");
      const i = steps.indexOf(s);
      let state = "todo";
      if (status === "succeeded" || i < idx) state = "done";
      else if (i === idx) state = status === "failed" ? "error" : "active";
      li.className = state;
      li.textContent = STEP_LABELS[s] || s;
      if (state === "active") li.setAttribute("aria-current", "step");
      const sr = document.createElement("span");
      sr.className = "sr-only";
      sr.textContent = { done: " (done)", active: " (in progress)", error: " (failed)", todo: "" }[state];
      li.append(sr);
      return li;
    }));
  }

  function renderClip(job, clip) {
    let entry = clipState.get(clip.index);
    if (!entry) {
      const el = $("#clip-template").content.firstElementChild.cloneNode(true);
      $("#clips").append(el);
      entry = { el, version: null };
      clipState.set(clip.index, entry);
      $(".restyle", el).addEventListener("submit", (e) => onRestyle(e, job.id, clip.index, entry));
      el.id = `clip-${clip.index}`;
      $(".clip-edit", el).href = `/editor.html?id=${job.id}&clip=${clip.index}`;
    }
    const { el } = entry;
    $(".clip-title", el).textContent = clip.title;
    $(".clip-hook", el).textContent = clip.hook;
    $(".clip-duration", el).textContent = formatDuration(clip.duration);
    const score = $(".score", el);
    score.textContent = `${Math.round(clip.score)}`;
    score.classList.toggle("high", clip.score >= 75);
    score.setAttribute("aria-label", `Score ${Math.round(clip.score)} out of 100`);

    const ready = clip.status === "ready";
    const video = $(".clip-video", el);
    const placeholder = $(".clip-placeholder", el);
    placeholder.hidden = ready || clip.status === "failed";
    const version = `${clip.status}:${clip.subtitle_style}`;
    if (ready && entry.version !== version) {
      // Only set src when the clip is actually new, so polling does not interrupt playback.
      video.poster = clip.thumbnail_url;
      video.src = clip.video_url;
      video.setAttribute("aria-label", `Preview: ${clip.title}`);
    }
    entry.version = version;

    const dl = $(".clip-download", el);
    dl.href = ready ? clip.download_url : "#";
    dl.setAttribute("aria-disabled", String(!ready));
    dl.setAttribute("aria-label", `Download “${clip.title}”`);

    const err = $(".clip-error", el);
    err.hidden = clip.status !== "failed";
    err.textContent = clip.error || "This clip could not be rendered.";

    const select = $(".restyle-select", el);
    if (document.activeElement !== select) select.value = clip.subtitle_style;
    const btn = $(".restyle button", el);
    btn.disabled = !ready && clip.status !== "failed";
    btn.textContent = clip.status === "rendering" ? "Rendering …" : "Re-render";
    const edit = $(".clip-edit", el);
    const editable = ready || clip.status === "failed";
    edit.setAttribute("aria-disabled", String(!editable));
    edit.classList.toggle("disabled", !editable);
    edit.setAttribute("aria-label", `Edit “${clip.title}”`);
  }

  async function onRestyle(e, jobId, index, entry) {
    e.preventDefault();
    const style = $(".restyle-select", entry.el).value;
    const btn = $(".restyle button", entry.el);
    btn.disabled = true;
    try {
      const job = await api(`/api/jobs/${jobId}/clips/${index}/rerender`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ subtitle_style: style }),
      });
      render(job);
      schedule(1500);
    } catch (err) {
      const box = $(".clip-error", entry.el);
      box.hidden = false;
      box.textContent = err.message;
      btn.disabled = false;
    }
  }

  document.addEventListener("visibilitychange", () => { if (!document.hidden) schedule(0); });
  poll();
}

initNav();
if ($("#job-form")) initLanding();
if ($("#steps")) initJob();
if ($("#auth-form")) initLogin();
if ($("#forgot-form")) initReset();
if ($("#account")) initAccount();

export { formatDuration, STYLE_NAMES };
