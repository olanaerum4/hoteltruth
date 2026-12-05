// Klipp frontend – ingen byggesteg, ingen avhengigheter.

const STEP_LABELS = {
  queued: "I kø",
  download: "Henter video",
  probe: "Sjekker video",
  extract_audio: "Henter lyd",
  transcribe: "Transkriberer",
  select: "Velger øyeblikk",
  render: "Lager klipp",
  done: "Ferdig",
};
const STATUS_TEXT = {
  queued: "Venter i kø …",
  download: "Laster ned videoen …",
  probe: "Sjekker at videoen kan brukes …",
  extract_audio: "Henter ut lydsporet …",
  transcribe: "Transkriberer tale med tidsstempler – dette tar ofte lengst …",
  select: "AI-redaktøren leter etter de beste øyeblikkene …",
  render: "Klipper, beskjærer og brenner inn undertekster …",
  done: "Ferdig!",
};
const STYLE_NAMES = { bold: "Fet", clean: "Ren", karaoke: "Karaoke" };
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
    const err = new Error(errorMessage(body, `Feil ${res.status}`));
    err.status = res.status;
    throw err;
  }
  return body;
}

function formatDuration(sec) {
  const s = Math.round(sec);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/* ---------------------------------------------------------------- Landingsside */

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

  api("/api/config").then((cfg) => {
    maxBytes = cfg.max_upload_mb * 1024 * 1024;
    $("#max-mb").textContent = cfg.max_upload_mb;
    const def = form.querySelector(`input[name=subtitle_style][value="${cfg.default_subtitle_style}"]`);
    if (def) def.checked = true;
  }).catch(() => {});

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
    if (!file && !url) return showError("Lim inn en lenke eller velg en videofil.");
    if (!file && !/^https?:\/\//i.test(url)) return showError("Lenken må starte med http:// eller https://.");
    if (file && file.size > maxBytes) return showError(`Filen er for stor (maks ${Math.round(maxBytes / 1024 / 1024)} MB).`);
    if (file && file.type && !file.type.startsWith("video/")) return showError("Filen ser ikke ut som en video.");
    if (!$("#rights").checked) return showError("Du må bekrefte at du har rettigheter til videoen.");

    const data = new FormData();
    if (file) data.append("file", file); else data.append("url", url);
    data.append("rights_confirmed", "true");
    data.append("subtitle_style", form.querySelector("input[name=subtitle_style]:checked").value);

    submit.disabled = true;
    submit.textContent = file ? "Laster opp …" : "Starter …";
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
        text.textContent = pct < 100 ? `${pct} %` : "Sjekker filen …";
      });
    }
    xhr.addEventListener("load", () => {
      let body = null;
      try { body = JSON.parse(xhr.responseText); } catch { /* ignorer */ }
      if (xhr.status >= 200 && xhr.status < 300 && body?.id) {
        window.location.href = `/job.html?id=${encodeURIComponent(body.id)}`;
        return;
      }
      reset();
      showError(errorMessage(body, xhr.status === 429 ? "For mange jobber. Prøv igjen senere." : "Noe gikk galt. Prøv igjen."));
    });
    xhr.addEventListener("error", () => { reset(); showError("Fikk ikke kontakt med serveren. Sjekk nettverket og prøv igjen."); });
    xhr.send(data);

    function reset() {
      submit.disabled = false;
      submit.textContent = "Lag klipp";
      progress.hidden = true;
      bar.value = 0;
    }
  });
}

/* ---------------------------------------------------------------- Jobbside */

function initJob() {
  const id = new URLSearchParams(location.search).get("id");
  const clipState = new Map(); // indeks -> {el, version}
  let timer = null;
  let failures = 0;

  if (!id || !/^[0-9a-f]{32}$/.test(id)) return showNotFound();

  function showNotFound() {
    $("#loading").hidden = true;
    $("#not-found").hidden = false;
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
      $("#status-text").textContent = "Mistet kontakten med serveren – prøver igjen …";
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
    document.title = `${job.title || "Jobb"} – Klipp`;
    $("#job-title").textContent = job.title || (job.status === "succeeded" ? "Klippene er klare" : "Behandler video");
    $("#job-source").textContent = job.source ? `Kilde: ${job.source}` : "";

    const badge = $("#job-badge");
    badge.className = `badge ${job.status}`;
    badge.textContent = { queued: "I kø", running: "Jobber", succeeded: "Ferdig", failed: "Feilet", expired: "Slettet" }[job.status] || job.status;

    const pct = Math.round(job.progress * 100);
    $("#progress-fill").style.width = `${pct}%`;
    $("#progressbar").setAttribute("aria-valuenow", String(pct));
    $("#progress-pct").textContent = `${pct} %`;

    const failed = job.status === "failed" || job.status === "expired";
    const step = job.step || "queued";
    $("#status-text").textContent = failed ? "Stoppet." : (job.status === "succeeded" ? STATUS_TEXT.done : STATUS_TEXT[step] || "Jobber …");
    renderSteps(job.steps, step, job.status);
    $("#progress-card").hidden = job.status === "succeeded";

    $("#job-error").hidden = !failed;
    if (failed) $("#job-error-text").textContent = job.error?.message || "Ukjent feil.";
    const warning = $("#job-warning");
    warning.hidden = !(job.status === "succeeded" && job.error);
    warning.textContent = job.error?.message || "";

    $("#results").hidden = job.clips.length === 0 && job.status !== "succeeded";
    $("#results-empty").hidden = job.clips.length > 0;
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
      sr.textContent = { done: " (ferdig)", active: " (pågår)", error: " (feilet)", todo: "" }[state];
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
    }
    const { el } = entry;
    $(".clip-title", el).textContent = clip.title;
    $(".clip-hook", el).textContent = clip.hook;
    $(".clip-duration", el).textContent = formatDuration(clip.duration);
    const score = $(".score", el);
    score.textContent = `${Math.round(clip.score)}`;
    score.classList.toggle("high", clip.score >= 75);
    score.setAttribute("aria-label", `Score ${Math.round(clip.score)} av 100`);

    const ready = clip.status === "ready";
    const video = $(".clip-video", el);
    const placeholder = $(".clip-placeholder", el);
    placeholder.hidden = ready || clip.status === "failed";
    const version = `${clip.status}:${clip.subtitle_style}`;
    if (ready && entry.version !== version) {
      // Sett kilde bare når klippet faktisk er nytt, så avspilling ikke avbrytes av polling.
      video.poster = clip.thumbnail_url;
      video.src = clip.video_url;
      video.setAttribute("aria-label", `Forhåndsvisning: ${clip.title}`);
    }
    entry.version = version;

    const dl = $(".clip-download", el);
    dl.href = ready ? clip.download_url : "#";
    dl.setAttribute("aria-disabled", String(!ready));
    dl.setAttribute("aria-label", `Last ned «${clip.title}»`);

    const err = $(".clip-error", el);
    err.hidden = clip.status !== "failed";
    err.textContent = clip.error || "Klippet kunne ikke rendres.";

    const select = $(".restyle-select", el);
    if (document.activeElement !== select) select.value = clip.subtitle_style;
    const btn = $(".restyle button", el);
    btn.disabled = !ready && clip.status !== "failed";
    btn.textContent = clip.status === "rendering" ? "Rendres …" : "Render på nytt";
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

if ($("#job-form")) initLanding();
if ($("#steps")) initJob();

export { formatDuration, STYLE_NAMES };
