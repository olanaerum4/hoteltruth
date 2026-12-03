import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const cfg = window.PROSJEKTER || {};
const $ = (s) => document.querySelector(s);
const vis = (id) => {
  for (const s of ["login", "oppsett", "ingen-tilgang", "app"]) $("#" + s).hidden = s !== id;
};

if (!cfg.supabaseUrl || !cfg.supabaseAnonKey) {
  vis("oppsett");
  throw new Error("Supabase er ikke konfigurert i config.js");
}

const sb = createClient(cfg.supabaseUrl, cfg.supabaseAnonKey);

const STATUS = {
  ide: { navn: "Idé", ikon: "💡" },
  aktiv: { navn: "Aktiv", ikon: "🚀" },
  pause: { navn: "På pause", ikon: "⏸️" },
  ferdig: { navn: "Ferdig", ikon: "✅" },
  arkivert: { navn: "Arkivert", ikon: "📦" },
};
const PRIO = { 1: "🔥 Høy", 2: "Middels", 3: "Lav" };

let prosjekter = [];
let oppgaver = [];
let filter = "alle";
let redigerer = null; // id for prosjektet som er åpent i dialogen

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const tryggUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "");
const vert = (u) => { try { return new URL(u).host.replace(/^www\./, ""); } catch { return u; } };

function toast(tekst, feil = false) {
  const t = $("#toast");
  t.textContent = tekst;
  t.className = "toast" + (feil ? " feil" : "");
  t.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (t.hidden = true), 2600);
}

function relativTid(iso) {
  const d = (Date.now() - new Date(iso)) / 1000;
  if (d < 60) return "nå nettopp";
  if (d < 3600) return `${Math.floor(d / 60)} min siden`;
  if (d < 86400) return `${Math.floor(d / 3600)} t siden`;
  if (d < 86400 * 30) return `${Math.floor(d / 86400)} d siden`;
  return new Date(iso).toLocaleDateString("nb-NO", { day: "numeric", month: "short", year: "numeric" });
}

function fristInfo(frist) {
  if (!frist) return null;
  const dager = Math.round((new Date(frist + "T00:00") - new Date(new Date().toDateString())) / 864e5);
  const dato = new Date(frist + "T00:00").toLocaleDateString("nb-NO", { day: "numeric", month: "short" });
  if (dager < 0) return { tekst: `⏰ ${dato} (passert)`, klasse: "rod" };
  if (dager === 0) return { tekst: "⏰ I dag", klasse: "rod" };
  if (dager <= 7) return { tekst: `⏰ ${dato} (${dager} d)`, klasse: "gul" };
  return { tekst: `📅 ${dato}`, klasse: "" };
}

// ---------- Innlogging ----------
let registrer = false;
$("#bytt-modus").onclick = () => {
  registrer = !registrer;
  $("#login-knapp").textContent = registrer ? "Opprett konto" : "Logg inn";
  $("#bytt-modus").textContent = registrer ? "Har du konto? Logg inn" : "Første gang? Opprett konto";
  $("#login-tekst").textContent = registrer ? "Lag en konto med e-posten din." : "Logg inn for å se prosjektene dine.";
  $("#login-form").passord.autocomplete = registrer ? "new-password" : "current-password";
};

$("#login-form").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  const feil = $("#login-feil");
  feil.hidden = true;
  $("#login-knapp").disabled = true;
  const creds = { email: f.epost.value.trim(), password: f.passord.value };
  const { data, error } = registrer ? await sb.auth.signUp(creds) : await sb.auth.signInWithPassword(creds);
  $("#login-knapp").disabled = false;
  if (error) {
    feil.textContent = error.message === "Invalid login credentials" ? "Feil e-post eller passord." : error.message;
    feil.hidden = false;
  } else if (registrer && !data.session) {
    feil.textContent = "Konto opprettet! Bekreft e-posten din, og logg så inn her.";
    feil.hidden = false;
  }
};

async function loggUt() {
  await sb.auth.signOut();
  vis("login");
}
$("#logg-ut").onclick = loggUt;
$("#logg-ut-2").onclick = loggUt;

let startet = false;
sb.auth.onAuthStateChange((_event, session) => {
  if (!session) { startet = false; vis("login"); return; }
  if (startet) return;
  startet = true;
  setTimeout(start, 0);
});

async function start() {
  const { data: eier, error } = await sb.rpc("er_eier");
  if (error || !eier) { vis("ingen-tilgang"); return; }
  vis("app");
  await last();
}

// ---------- Data ----------
async function last() {
  const [p, o] = await Promise.all([
    sb.from("prosjekter").select("*"),
    sb.from("oppgaver").select("*").order("opprettet"),
  ]);
  if (p.error || o.error) return toast("Kunne ikke hente data: " + (p.error || o.error).message, true);
  prosjekter = p.data;
  oppgaver = o.data;
  tegn();
}

function sorter(liste) {
  const s = $("#sortering").value;
  return [...liste].sort((a, b) => {
    if (s === "prioritet") return a.prioritet - b.prioritet || new Date(b.oppdatert) - new Date(a.oppdatert);
    if (s === "frist") return (a.frist || "9999") .localeCompare(b.frist || "9999");
    if (s === "navn") return a.navn.localeCompare(b.navn, "nb");
    return new Date(b.oppdatert) - new Date(a.oppdatert);
  });
}

function tegn() {
  const q = $("#sok").value.trim().toLowerCase();
  const treff = prosjekter.filter((p) => {
    if (filter === "alle" ? p.status === "arkivert" : p.status !== filter) return false;
    if (!q) return true;
    return [p.navn, p.beskrivelse, p.neste_steg, p.notater, p.tagger.join(" ")].join(" ").toLowerCase().includes(q);
  });

  // Statistikk
  const tell = (st) => prosjekter.filter((p) => p.status === st).length;
  const åpne = oppgaver.filter((o) => !o.ferdig).length;
  $("#stats").innerHTML = [
    ["🚀", tell("aktiv"), "aktive"],
    ["💡", tell("ide"), "idéer"],
    ["⏸️", tell("pause"), "på pause"],
    ["✅", tell("ferdig"), "ferdige"],
    ["📝", åpne, "åpne oppgaver"],
  ].map(([i, n, t]) => `<div class="stat card"><span class="stat-ikon">${i}</span><b>${n}</b><span>${t}</span></div>`).join("");

  $("#liste").innerHTML = sorter(treff).map(kort).join("");
  $("#tom").hidden = treff.length > 0;
  $("#tom").innerHTML = prosjekter.length
    ? "Ingen prosjekter matcher her 🔍"
    : "Ingen prosjekter her ennå — trykk <b>+ Nytt prosjekt</b> for å komme i gang ✨";
}

function kort(p) {
  const st = STATUS[p.status];
  const mine = oppgaver.filter((o) => o.prosjekt_id === p.id);
  const ferdige = mine.filter((o) => o.ferdig).length;
  const frist = fristInfo(p.frist);
  const lenke = tryggUrl(p.lenke), repo = tryggUrl(p.repo);
  return `
  <article class="card prosjekt" data-id="${p.id}" style="--farge:${esc(p.farge)}">
    <div class="kort-topp">
      <h3>${esc(p.navn)}</h3>
      <span class="badge st-${p.status}">${st.ikon} ${st.navn}</span>
    </div>
    ${p.beskrivelse ? `<p class="beskrivelse">${esc(p.beskrivelse)}</p>` : ""}
    ${p.neste_steg ? `<p class="neste"><span>Neste:</span> ${esc(p.neste_steg)}</p>` : ""}
    ${mine.length ? `<div class="fremdrift" title="${ferdige} av ${mine.length} oppgaver"><div style="width:${(ferdige / mine.length) * 100}%"></div></div>
      <p class="muted liten">${ferdige}/${mine.length} oppgaver ferdig</p>` : ""}
    <div class="meta">
      ${p.prioritet === 1 ? `<span class="pill rod">${PRIO[1]}</span>` : ""}
      ${frist ? `<span class="pill ${frist.klasse}">${frist.tekst}</span>` : ""}
      ${p.tagger.map((t) => `<span class="pill tag">#${esc(t)}</span>`).join("")}
    </div>
    <div class="kort-fot">
      ${lenke ? `<a href="${esc(lenke)}" target="_blank" rel="noopener noreferrer">🌐 ${esc(vert(lenke))}</a>` : ""}
      ${repo ? `<a href="${esc(repo)}" target="_blank" rel="noopener noreferrer">💻 Repo</a>` : ""}
      <span class="spacer"></span>
      <span class="muted liten">${relativTid(p.oppdatert)}</span>
    </div>
  </article>`;
}

// ---------- Filter / søk ----------
$("#filter").onclick = (e) => {
  const b = e.target.closest("[data-status]");
  if (!b) return;
  filter = b.dataset.status;
  document.querySelectorAll("#filter .chip").forEach((c) => c.classList.toggle("valgt", c === b));
  tegn();
};
$("#sok").oninput = tegn;
$("#sortering").onchange = tegn;
document.addEventListener("keydown", (e) => {
  if (e.key === "/" && !$("#app").hidden && !$("#dialog").open && document.activeElement.tagName !== "INPUT") {
    e.preventDefault();
    $("#sok").focus();
  }
});

// ---------- Dialog ----------
const dialog = $("#dialog"), skjema = $("#skjema");

function åpne(p = null) {
  redigerer = p?.id ?? null;
  skjema.reset();
  $("#dialog-tittel").textContent = p ? p.navn : "Nytt prosjekt";
  $("#slett").hidden = !p;
  $("#oppgave-seksjon").hidden = !p;
  const v = p || { status: "aktiv", prioritet: 2, farge: "#6366f1", tagger: [] };
  for (const k of ["navn", "beskrivelse", "status", "prioritet", "neste_steg", "lenke", "repo", "notater", "farge"]) {
    if (v[k] !== undefined) skjema[k].value = v[k];
  }
  skjema.frist.value = v.frist || "";
  skjema.tagger.value = (v.tagger || []).join(", ");
  tegnOppgaver();
  dialog.showModal();
  if (!p) skjema.navn.focus();
}

$("#nytt").onclick = () => åpne();
$("#liste").onclick = (e) => {
  if (e.target.closest("a")) return;
  const k = e.target.closest(".prosjekt");
  if (k) åpne(prosjekter.find((p) => p.id === k.dataset.id));
};
$("#lukk").onclick = $("#avbryt").onclick = () => dialog.close();

skjema.onsubmit = async (e) => {
  e.preventDefault();
  const rad = {
    navn: skjema.navn.value.trim(),
    beskrivelse: skjema.beskrivelse.value.trim(),
    status: skjema.status.value,
    prioritet: Number(skjema.prioritet.value),
    neste_steg: skjema.neste_steg.value.trim(),
    lenke: skjema.lenke.value.trim(),
    repo: skjema.repo.value.trim(),
    notater: skjema.notater.value,
    farge: skjema.farge.value,
    frist: skjema.frist.value || null,
    tagger: [...new Set(skjema.tagger.value.split(",").map((t) => t.trim().replace(/^#/, "")).filter(Boolean))],
  };
  const { error } = redigerer
    ? await sb.from("prosjekter").update(rad).eq("id", redigerer)
    : await sb.from("prosjekter").insert(rad);
  if (error) return toast("Kunne ikke lagre: " + error.message, true);
  dialog.close();
  toast(redigerer ? "Lagret ✔" : "Prosjekt opprettet 🎉");
  await last();
};

$("#slett").onclick = async () => {
  const p = prosjekter.find((x) => x.id === redigerer);
  if (!p || !confirm(`Slette «${p.navn}» for godt? Tips: du kan også arkivere det.`)) return;
  const { error } = await sb.from("prosjekter").delete().eq("id", p.id);
  if (error) return toast("Kunne ikke slette: " + error.message, true);
  dialog.close();
  toast("Slettet");
  await last();
};

// ---------- Oppgaver ----------
function tegnOppgaver() {
  const mine = oppgaver.filter((o) => o.prosjekt_id === redigerer);
  $("#oppgaver").innerHTML = mine.map((o) => `
    <li data-id="${o.id}" class="${o.ferdig ? "ferdig" : ""}">
      <label><input type="checkbox" ${o.ferdig ? "checked" : ""}> <span>${esc(o.tekst)}</span></label>
      <button type="button" class="slett-oppgave" aria-label="Slett oppgave">×</button>
    </li>`).join("") || `<li class="muted liten">Ingen oppgaver ennå.</li>`;
}

async function leggTilOppgave() {
  const inp = $("#ny-oppgave");
  const tekst = inp.value.trim();
  if (!tekst || !redigerer) return;
  const { data, error } = await sb.from("oppgaver").insert({ prosjekt_id: redigerer, tekst }).select().single();
  if (error) return toast("Kunne ikke legge til: " + error.message, true);
  oppgaver.push(data);
  inp.value = "";
  tegnOppgaver();
  tegn();
}
$("#legg-til-oppgave").onclick = leggTilOppgave;
$("#ny-oppgave").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); leggTilOppgave(); } };

$("#oppgaver").onclick = async (e) => {
  const li = e.target.closest("li[data-id]");
  if (!li) return;
  const o = oppgaver.find((x) => x.id === li.dataset.id);
  if (e.target.matches(".slett-oppgave")) {
    const { error } = await sb.from("oppgaver").delete().eq("id", o.id);
    if (error) return toast(error.message, true);
    oppgaver = oppgaver.filter((x) => x !== o);
  } else if (e.target.matches("input[type=checkbox]")) {
    const { error } = await sb.from("oppgaver").update({ ferdig: e.target.checked }).eq("id", o.id);
    if (error) return toast(error.message, true);
    o.ferdig = e.target.checked;
  } else return;
  tegnOppgaver();
  tegn();
};
