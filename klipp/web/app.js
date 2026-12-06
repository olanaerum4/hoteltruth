// Snipt frontend – no build step, no dependencies.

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

  api("/api/config").then((cfg) => {
    maxBytes = cfg.max_upload_mb * 1024 * 1024;
    $("#max-mb").textContent = cfg.max_upload_mb;
    const def = form.querySelector(`input[name=subtitle_style][value="${cfg.default_subtitle_style}"]`);
    if (def) def.checked = true;
    if (cfg.visual_mode) {
      $("#visual-option").hidden = false;
      $("#visual-max").textContent = cfg.visual_max_minutes;
    }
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
    if (!file && !url) return showError("Paste a link or choose a video file.");
    if (!file && !/^https?:\/\//i.test(url)) return showError("The link must start with http:// or https://.");
    if (file && file.size > maxBytes) return showError(`The file is too large (max ${Math.round(maxBytes / 1024 / 1024)} MB).`);
    if (file && file.type && !file.type.startsWith("video/")) return showError("That file doesn't look like a video.");
    if (!$("#rights").checked) return showError("Please confirm that you have the rights to this video.");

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
        window.location.href = `/job.html?id=${encodeURIComponent(body.id)}`;
        return;
      }
      reset();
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
      setupEditor(job.id, clip.index, entry);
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
    entry.busy = clip.status === "rendering";
    updateEditor(entry);
  }

  /* Text editing: delete words = cut video */
  function setupEditor(jobId, index, entry) {
    const details = $(".edit", entry.el);
    entry.removed = new Set();
    entry.saved = new Set();
    details.addEventListener("toggle", async () => {
      if (!details.open || entry.words) return;
      const box = $(".words", entry.el);
      box.textContent = "Loading …";
      try {
        const data = await api(`/api/jobs/${jobId}/clips/${index}/transcript`);
        entry.words = data.words;
        entry.removed = new Set(data.removed);
        entry.saved = new Set(data.removed);
        box.textContent = "";
        data.words.forEach((w, i) => {
          const b = document.createElement("button");
          b.type = "button";
          b.className = "word";
          b.textContent = w.text;
          b.dataset.i = i;
          b.addEventListener("click", () => {
            if (entry.removed.has(i)) entry.removed.delete(i); else entry.removed.add(i);
            updateEditor(entry);
          });
          box.append(b, " ");
        });
        updateEditor(entry);
      } catch (err) {
        box.textContent = err.message;
      }
    });
    $(".edit-reset", entry.el).addEventListener("click", () => {
      entry.removed = new Set();
      updateEditor(entry);
    });
    $(".edit-apply", entry.el).addEventListener("click", async () => {
      const apply = $(".edit-apply", entry.el);
      apply.disabled = true;
      try {
        const job = await api(`/api/jobs/${jobId}/clips/${index}/edit`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ removed: [...entry.removed].sort((a, b) => a - b) }),
        });
        entry.saved = new Set(entry.removed);
        render(job);
        schedule(1500);
      } catch (err) {
        $(".edit-info", entry.el).textContent = err.message;
        apply.disabled = false;
      }
    });
  }

  function updateEditor(entry) {
    if (!entry.words) return;
    let seconds = 0;
    entry.el.querySelectorAll(".word").forEach((b) => {
      const i = Number(b.dataset.i);
      const gone = entry.removed.has(i);
      b.classList.toggle("removed", gone);
      b.setAttribute("aria-pressed", String(gone));
      b.title = gone ? "Removed – click to restore" : "Click to remove";
      if (gone) seconds += entry.words[i].end - entry.words[i].start;
    });
    const same = entry.removed.size === entry.saved.size && [...entry.removed].every((i) => entry.saved.has(i));
    const apply = $(".edit-apply", entry.el);
    apply.disabled = same || entry.busy;
    apply.textContent = entry.busy ? "Rendering …" : "Apply cuts";
    $(".edit-info", entry.el).textContent = entry.removed.size
      ? `${entry.removed.size} word${entry.removed.size === 1 ? "" : "s"} removed (about ${seconds.toFixed(1)} s)`
      : "";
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
