import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const cfg = window.PROSJEKTER || {};
const KURS = { NOK: 1, USD: 10.5, EUR: 11.7, ...(cfg.kurs || {}) };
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
const KATEGORI = { abonnement: "🔁 Abonnement", api: "🤖 API", hosting: "☁️ Hosting", annet: "📎 Annet", domene: "🌐 Domene" };
const INTERVALL = { maned: "per måned", aar: "per år", engang: "engangs" };
const DOMENE_VARSEL_DAGER = 30;

let D = { prosjekter: [], oppgaver: [], kostnader: [], domener: [], timer: [] };
let fane = "prosjekter";
let filter = "alle";
let todoVis = "apne";
let ukeOffset = 0;
let redigerer = null; // id for prosjektet som er åpent i prosjekt-dialogen

// ---------- Hjelpere ----------
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const tryggUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "");
const vert = (u) => { try { return new URL(u).host.replace(/^www\./, ""); } catch { return u; } };
const z = (n) => String(n).padStart(2, "0");
const isoDato = (d) => `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}`;
const iDag = () => isoDato(new Date());
const tilDato = (s) => new Date(s + "T00:00");
const dagerTil = (s) => Math.round((tilDato(s) - tilDato(iDag())) / 864e5);
const kortDato = (s) => tilDato(s).toLocaleDateString("nb-NO", { day: "numeric", month: "short" });
const langDato = (s) => tilDato(s).toLocaleDateString("nb-NO", { day: "numeric", month: "short", year: "numeric" });
const krF = new Intl.NumberFormat("nb-NO", { style: "currency", currency: "NOK", maximumFractionDigits: 0 });
const kr = (n) => krF.format(Math.round(n || 0));
const belopF = (n, v) => new Intl.NumberFormat("nb-NO", { style: "currency", currency: v, maximumFractionDigits: 2 }).format(n || 0);
const t = (n) => `${Number(n || 0).toLocaleString("nb-NO", { maximumFractionDigits: 2 })} t`;
const tilNok = (belop, valuta) => Number(belop || 0) * (KURS[valuta] ?? 1);
const prosjekt = (id) => D.prosjekter.find((p) => p.id === id);

function prosjektPill(id) {
  const p = prosjekt(id);
  if (!p) return `<span class="pill">Generelt</span>`;
  return `<button type="button" class="pill prosjekt-pill" data-apne="${p.id}" style="--farge:${esc(p.farge)}">${esc(p.navn)}</button>`;
}

function prosjektValg(valgt = "", tomTekst = "Uten prosjekt") {
  const aktive = D.prosjekter.filter((p) => p.status !== "arkivert").sort((a, b) => a.navn.localeCompare(b.navn, "nb"));
  return `<option value="">${tomTekst}</option>` +
    aktive.map((p) => `<option value="${p.id}" ${p.id === valgt ? "selected" : ""}>${esc(p.navn)}</option>`).join("");
}

function toast(tekst, feil = false) {
  const el = $("#toast");
  el.textContent = tekst;
  el.className = "toast" + (feil ? " feil" : "");
  el.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (el.hidden = true), 2600);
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
  const dager = dagerTil(frist);
  if (dager < 0) return { tekst: `⏰ ${kortDato(frist)} (passert)`, klasse: "rod" };
  if (dager === 0) return { tekst: "⏰ I dag", klasse: "rod" };
  if (dager === 1) return { tekst: "⏰ I morgen", klasse: "gul" };
  if (dager <= 7) return { tekst: `⏰ ${kortDato(frist)} (${dager} d)`, klasse: "gul" };
  return { tekst: `📅 ${kortDato(frist)}`, klasse: "" };
}

// Kostnader: alt regnes om til NOK per måned
function kostPerMnd(k) {
  const nok = tilNok(k.belop, k.valuta);
  return k.intervall === "maned" ? nok : k.intervall === "aar" ? nok / 12 : 0;
}
const domenePerMnd = (d) => tilNok(d.pris_aar, d.valuta) / 12;

// Ruller en betalingsdato fremover til den ligger i dag eller senere
function nesteBetaling(k) {
  if (!k.neste_betaling || k.intervall === "engang") return k.neste_betaling;
  const d = tilDato(k.neste_betaling), idag = tilDato(iDag());
  let n = 0;
  while (d < idag && n++ < 600) {
    if (k.intervall === "maned") d.setMonth(d.getMonth() + 1); else d.setFullYear(d.getFullYear() + 1);
  }
  return isoDato(d);
}

function prosjektKostnad(id) {
  return D.kostnader.filter((k) => k.prosjekt_id === id).reduce((s, k) => s + kostPerMnd(k), 0) +
    D.domener.filter((d) => d.prosjekt_id === id).reduce((s, d) => s + domenePerMnd(d), 0);
}

// Uker (mandag–søndag)
function ukeStart(offset = 0) {
  const d = tilDato(iDag());
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7) + offset * 7);
  return d;
}
function ukeDager(offset = 0) {
  const s = ukeStart(offset);
  return Array.from({ length: 7 }, (_, i) => { const d = new Date(s); d.setDate(s.getDate() + i); return isoDato(d); });
}
function ukenummer(dato) {
  const d = tilDato(dato);
  d.setDate(d.getDate() + 3 - ((d.getDay() + 6) % 7));
  const uke1 = new Date(d.getFullYear(), 0, 4);
  return 1 + Math.round(((d - uke1) / 864e5 - 3 + ((uke1.getDay() + 6) % 7)) / 7);
}
const timerIUke = (offset, prosjektId) => {
  const dager = ukeDager(offset);
  return D.timer.filter((x) => dager.includes(x.dato) && (prosjektId === undefined || x.prosjekt_id === prosjektId))
    .reduce((s, x) => s + Number(x.timer), 0);
};

const domeneVarsel = (d) => d.utloper && !d.auto_fornyelse && dagerTil(d.utloper) <= DOMENE_VARSEL_DAGER;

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
  velgFane((location.hash || "#prosjekter").slice(1), false);
  $("#timer-skjema").dato.value = iDag();
  await last();
}

// ---------- Data ----------
async function last() {
  const tabeller = ["prosjekter", "oppgaver", "kostnader", "domener", "timer"];
  const svar = await Promise.all(tabeller.map((tb) => sb.from(tb).select("*").order("opprettet")));
  const feil = svar.find((r) => r.error);
  if (feil) return toast("Kunne ikke hente data: " + feil.error.message, true);
  tabeller.forEach((tb, i) => (D[tb] = svar[i].data));
  tegnAlt();
}

async function lagreRad(tabell, rad, id) {
  const { error } = id ? await sb.from(tabell).update(rad).eq("id", id) : await sb.from(tabell).insert(rad);
  if (error) { toast("Kunne ikke lagre: " + error.message, true); return false; }
  return true;
}
async function slettRad(tabell, id) {
  const { error } = await sb.from(tabell).delete().eq("id", id);
  if (error) { toast("Kunne ikke slette: " + error.message, true); return false; }
  return true;
}

function tegnAlt() {
  tegnVarsler();
  tegnProsjekter();
  tegnTodo();
  tegnKostnader();
  tegnDomener();
  tegnTimer();
  if (redigerer && $("#dialog").open) tegnOppgaver();
}

// ---------- Faner ----------
function velgFane(navn, oppdaterHash = true) {
  if (!["prosjekter", "todo", "kostnader", "domener", "timer"].includes(navn)) navn = "prosjekter";
  fane = navn;
  document.querySelectorAll("#faner .fane").forEach((b) => b.classList.toggle("valgt", b.dataset.fane === navn));
  document.querySelectorAll(".visning").forEach((v) => (v.hidden = v.id !== "v-" + navn));
  if (oppdaterHash && location.hash !== "#" + navn) history.pushState(null, "", "#" + navn);
}
window.addEventListener("hashchange", () => velgFane(location.hash.slice(1), false));
window.addEventListener("popstate", () => velgFane((location.hash || "#prosjekter").slice(1), false));
$("#faner").onclick = (e) => {
  const b = e.target.closest("[data-fane]");
  if (b) velgFane(b.dataset.fane);
};

// Klikk på en prosjekt-pill hvor som helst åpner prosjektet
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-apne]");
  if (b && !b.closest("dialog")) åpne(prosjekt(b.dataset.apne));
});

// ---------- Varsler ----------
function tegnVarsler() {
  const v = [];
  for (const d of D.domener) {
    if (!d.utloper) continue;
    const dager = dagerTil(d.utloper);
    if (dager < 0 && !d.auto_fornyelse) v.push(["rod", `🌐 <b>${esc(d.domene)}</b> gikk ut ${langDato(d.utloper)}!`, "domener"]);
    else if (domeneVarsel(d)) v.push([dager <= 7 ? "rod" : "gul", `🌐 <b>${esc(d.domene)}</b> går ut om ${dager} ${dager === 1 ? "dag" : "dager"} (${langDato(d.utloper)}) og fornyes ikke automatisk`, "domener"]);
  }
  for (const k of D.kostnader) {
    const n = nesteBetaling(k);
    if (!n) continue;
    const dager = dagerTil(n);
    if (dager >= 0 && dager <= 7 && k.intervall !== "maned")
      v.push(["info", `💳 <b>${esc(k.navn)}</b> trekkes ${dager === 0 ? "i dag" : `om ${dager} d`}: ${belopF(k.belop, k.valuta)}`, "kostnader"]);
  }
  const forfalt = D.oppgaver.filter((o) => !o.ferdig && o.frist && dagerTil(o.frist) < 0).length;
  if (forfalt) v.push(["gul", `✅ ${forfalt} ${forfalt === 1 ? "oppgave har" : "oppgaver har"} passert fristen`, "todo"]);

  const el = $("#varsler");
  el.hidden = !v.length;
  el.innerHTML = v.map(([k, tekst, f]) => `<button class="varsel ${k}" data-til="${f}"><span>${tekst}</span><span class="pil">→</span></button>`).join("");

  const åpne = D.oppgaver.filter((o) => !o.ferdig).length;
  $("#todo-teller").hidden = !åpne;
  $("#todo-teller").textContent = åpne;
  const domVarsler = D.domener.filter((d) => domeneVarsel(d)).length;
  $("#domene-teller").hidden = !domVarsler;
  $("#domene-teller").textContent = domVarsler;
}
$("#varsler").onclick = (e) => {
  const b = e.target.closest("[data-til]");
  if (b) velgFane(b.dataset.til);
};

// ---------- Prosjekter ----------
function sorter(liste) {
  const s = $("#sortering").value;
  return [...liste].sort((a, b) => {
    if (s === "prioritet") return a.prioritet - b.prioritet || new Date(b.oppdatert) - new Date(a.oppdatert);
    if (s === "frist") return (a.frist || "9999").localeCompare(b.frist || "9999");
    if (s === "navn") return a.navn.localeCompare(b.navn, "nb");
    return new Date(b.oppdatert) - new Date(a.oppdatert);
  });
}

function tegnProsjekter() {
  const q = $("#sok").value.trim().toLowerCase();
  const treff = D.prosjekter.filter((p) => {
    if (filter === "alle" ? p.status === "arkivert" : p.status !== filter) return false;
    if (!q) return true;
    return [p.navn, p.beskrivelse, p.neste_steg, p.notater, p.tagger.join(" ")].join(" ").toLowerCase().includes(q);
  });

  const tell = (st) => D.prosjekter.filter((p) => p.status === st).length;
  const åpne = D.oppgaver.filter((o) => !o.ferdig).length;
  const mnd = D.kostnader.reduce((s, k) => s + kostPerMnd(k), 0) + D.domener.reduce((s, d) => s + domenePerMnd(d), 0);
  $("#stats").innerHTML = [
    ["🚀", tell("aktiv"), "aktive", "prosjekter"],
    ["💡", tell("ide"), "idéer", "prosjekter"],
    ["📝", åpne, "åpne oppgaver", "todo"],
    ["💰", kr(mnd), "per måned", "kostnader"],
    ["⏱️", t(timerIUke(0)), "denne uka", "timer"],
  ].map(([i, n, tekst, f]) => `<button class="stat card" data-til-fane="${f}"><span class="stat-ikon">${i}</span><b>${n}</b><span>${tekst}</span></button>`).join("");

  $("#liste").innerHTML = sorter(treff).map(kort).join("");
  $("#tom").hidden = treff.length > 0;
  $("#tom").innerHTML = D.prosjekter.length
    ? "Ingen prosjekter matcher her 🔍"
    : "Ingen prosjekter her ennå — trykk <b>+ Nytt prosjekt</b> for å komme i gang ✨";
}
$("#stats").onclick = (e) => {
  const b = e.target.closest("[data-til-fane]");
  if (b && b.dataset.tilFane !== "prosjekter") velgFane(b.dataset.tilFane);
};

function kort(p) {
  const st = STATUS[p.status];
  const mine = D.oppgaver.filter((o) => o.prosjekt_id === p.id);
  const ferdige = mine.filter((o) => o.ferdig).length;
  const frist = fristInfo(p.frist);
  const lenke = tryggUrl(p.lenke), repo = tryggUrl(p.repo);
  const kost = prosjektKostnad(p.id);
  const uke = timerIUke(0, p.id);
  const domVarsel = D.domener.some((d) => d.prosjekt_id === p.id && domeneVarsel(d));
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
      ${domVarsel ? `<span class="pill rod">🌐 Domene går ut snart</span>` : ""}
      ${kost ? `<span class="pill">💰 ${kr(kost)}/mnd</span>` : ""}
      ${uke ? `<span class="pill">⏱️ ${t(uke)} denne uka</span>` : ""}
      ${p.tagger.map((tg) => `<span class="pill tag">#${esc(tg)}</span>`).join("")}
    </div>
    <div class="kort-fot">
      ${lenke ? `<a href="${esc(lenke)}" target="_blank" rel="noopener noreferrer">🌐 ${esc(vert(lenke))}</a>` : ""}
      ${repo ? `<a href="${esc(repo)}" target="_blank" rel="noopener noreferrer">💻 Repo</a>` : ""}
      <span class="spacer"></span>
      <span class="muted liten">${relativTid(p.oppdatert)}</span>
    </div>
  </article>`;
}

$("#filter").onclick = (e) => {
  const b = e.target.closest("[data-status]");
  if (!b) return;
  filter = b.dataset.status;
  document.querySelectorAll("#filter .chip").forEach((c) => c.classList.toggle("valgt", c === b));
  tegnProsjekter();
};
$("#sok").oninput = tegnProsjekter;
$("#sortering").onchange = tegnProsjekter;
document.addEventListener("keydown", (e) => {
  if (e.key !== "/" || $("#app").hidden || document.querySelector("dialog[open]")) return;
  if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
  e.preventDefault();
  velgFane("prosjekter");
  $("#sok").focus();
});

// ---------- Prosjekt-dialog ----------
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
  if (p) {
    const totalt = D.timer.filter((x) => x.prosjekt_id === p.id).reduce((s, x) => s + Number(x.timer), 0);
    const doms = D.domener.filter((d) => d.prosjekt_id === p.id);
    $("#prosjekt-sammendrag").innerHTML = [
      `💰 ${kr(prosjektKostnad(p.id))}/mnd`,
      `⏱️ ${t(timerIUke(0, p.id))} denne uka · ${t(totalt)} totalt`,
      doms.length ? `🌐 ${doms.map((d) => esc(d.domene)).join(", ")}` : "",
    ].filter(Boolean).join(" &nbsp;·&nbsp; ");
  }
  tegnOppgaver();
  dialog.showModal();
  if (!p) skjema.navn.focus();
}

$("#nytt").onclick = () => åpne();
$("#liste").onclick = (e) => {
  if (e.target.closest("a")) return;
  const k = e.target.closest(".prosjekt");
  if (k) åpne(prosjekt(k.dataset.id));
};
$("#lukk").onclick = $("#avbryt").onclick = () => dialog.close();
dialog.addEventListener("close", () => (redigerer = null));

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
    tagger: [...new Set(skjema.tagger.value.split(",").map((x) => x.trim().replace(/^#/, "")).filter(Boolean))],
  };
  const ny = !redigerer;
  if (!(await lagreRad("prosjekter", rad, redigerer))) return;
  dialog.close();
  toast(ny ? "Prosjekt opprettet 🎉" : "Lagret ✔");
  await last();
};

$("#slett").onclick = async () => {
  const p = prosjekt(redigerer);
  if (!p || !confirm(`Slette «${p.navn}» for godt? Oppgavene slettes også. Tips: du kan heller arkivere det.`)) return;
  if (!(await slettRad("prosjekter", p.id))) return;
  dialog.close();
  toast("Slettet");
  await last();
};

// Oppgaver inne i prosjekt-dialogen
function oppgaveRad(o, medProsjekt) {
  const frist = !o.ferdig && fristInfo(o.frist);
  return `
    <li data-oppgave="${o.id}" class="${o.ferdig ? "ferdig" : ""}">
      <label><input type="checkbox" ${o.ferdig ? "checked" : ""}> <span>${esc(o.tekst)}</span></label>
      <span class="rad-meta">
        ${medProsjekt ? prosjektPill(o.prosjekt_id) : ""}
        ${frist ? `<span class="pill ${frist.klasse}">${frist.tekst}</span>` : ""}
        <button type="button" class="ikonknapp" data-rediger aria-label="Rediger">✎</button>
        <button type="button" class="ikonknapp" data-slett-oppgave aria-label="Slett">×</button>
      </span>
    </li>`;
}

const sorterOppgaver = (liste) => [...liste].sort((a, b) =>
  (a.ferdig - b.ferdig) || (a.frist || "9999").localeCompare(b.frist || "9999") || a.opprettet.localeCompare(b.opprettet));

function tegnOppgaver() {
  const mine = sorterOppgaver(D.oppgaver.filter((o) => o.prosjekt_id === redigerer));
  $("#oppgaver").innerHTML = mine.map((o) => oppgaveRad(o, false)).join("") || `<li class="muted liten">Ingen oppgaver ennå. De dukker også opp på To do-siden.</li>`;
}

async function leggTilOppgave(tekst, prosjekt_id, frist) {
  const { data, error } = await sb.from("oppgaver").insert({ tekst, prosjekt_id: prosjekt_id || null, frist: frist || null }).select().single();
  if (error) { toast("Kunne ikke legge til: " + error.message, true); return false; }
  D.oppgaver.push(data);
  tegnAlt();
  return true;
}

async function leggTilFraDialog() {
  const inp = $("#ny-oppgave"), frist = $("#ny-oppgave-frist");
  const tekst = inp.value.trim();
  if (!tekst || !redigerer) return;
  if (await leggTilOppgave(tekst, redigerer, frist.value)) { inp.value = ""; frist.value = ""; inp.focus(); }
}
$("#legg-til-oppgave").onclick = leggTilFraDialog;
$("#ny-oppgave").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); leggTilFraDialog(); } };

// Felles håndtering av oppgavelister (både i dialogen og på To do-siden)
async function oppgaveKlikk(e) {
  const li = e.target.closest("li[data-oppgave]");
  if (!li) return;
  const o = D.oppgaver.find((x) => x.id === li.dataset.oppgave);
  if (!o) return;
  if (e.target.closest("[data-slett-oppgave]")) {
    if (!(await slettRad("oppgaver", o.id))) return;
    D.oppgaver = D.oppgaver.filter((x) => x !== o);
  } else if (e.target.closest("[data-rediger]")) {
    return redigerOppgave(o);
  } else if (e.target.matches("input[type=checkbox]")) {
    const { error } = await sb.from("oppgaver").update({ ferdig: e.target.checked }).eq("id", o.id);
    if (error) return toast(error.message, true);
    o.ferdig = e.target.checked;
    if (o.ferdig) toast("Bra jobba! 🎉");
  } else return;
  tegnAlt();
}
$("#oppgaver").onclick = oppgaveKlikk;
$("#todo-liste").onclick = oppgaveKlikk;

function redigerOppgave(o) {
  åpneSkjema({
    tittel: "Rediger oppgave",
    felter: [
      { navn: "tekst", label: "Oppgave", full: true, påkrevd: true },
      { navn: "prosjekt_id", label: "Prosjekt", type: "prosjekt" },
      { navn: "frist", label: "Frist", type: "date" },
    ],
    verdier: o,
    lagre: (rad) => lagreRad("oppgaver", rad, o.id),
    slett: () => slettRad("oppgaver", o.id),
  });
}

// ---------- To do ----------
function tegnTodo() {
  const valgtNy = $("#todo-prosjekt").value;
  $("#todo-prosjekt").innerHTML = prosjektValg(valgtNy, "Generelt (uten prosjekt)");
  const valgtFilter = $("#todo-prosjektfilter").value;
  $("#todo-prosjektfilter").innerHTML = `<option value="*">Alle</option>` + prosjektValg("", "Generelt").replace('value=""', 'value="-"');
  $("#todo-prosjektfilter").value = valgtFilter || "*";

  const pf = $("#todo-prosjektfilter").value;
  const liste = sorterOppgaver(D.oppgaver.filter((o) => {
    if (todoVis === "apne" && o.ferdig) return false;
    if (todoVis === "ferdige" && !o.ferdig) return false;
    if (pf === "-") return !o.prosjekt_id;
    if (pf !== "*") return o.prosjekt_id === pf;
    return true;
  }));
  $("#todo-liste").innerHTML = liste.map((o) => oppgaveRad(o, true)).join("") ||
    `<li class="tom-rad">${todoVis === "ferdige" ? "Ingen ferdige oppgaver ennå." : "Ingen åpne oppgaver – helt ajour! 🎉"}</li>`;
}
$("#todo-skjema").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  if (await leggTilOppgave(f.tekst.value.trim(), f.prosjekt_id.value, f.frist.value)) {
    f.tekst.value = ""; f.frist.value = ""; f.tekst.focus();
  }
};
$("#todo-filter").onclick = (e) => {
  const b = e.target.closest("[data-vis]");
  if (!b) return;
  todoVis = b.dataset.vis;
  document.querySelectorAll("#todo-filter .chip").forEach((c) => c.classList.toggle("valgt", c === b));
  tegnTodo();
};
$("#todo-prosjektfilter").onchange = tegnTodo;

// ---------- Kostnader ----------
function tegnKostnader() {
  const rader = [
    ...D.kostnader.map((k) => ({ type: "kost", id: k.id, navn: k.navn, prosjekt_id: k.prosjekt_id, kategori: k.kategori,
      belop: belopF(k.belop, k.valuta) + " " + INTERVALL[k.intervall], mnd: kostPerMnd(k), neste: nesteBetaling(k),
      engang: k.intervall === "engang" ? tilNok(k.belop, k.valuta) : 0 })),
    ...D.domener.map((d) => ({ type: "domene", id: d.id, navn: d.domene, prosjekt_id: d.prosjekt_id, kategori: "domene",
      belop: belopF(d.pris_aar, d.valuta) + " per år", mnd: domenePerMnd(d), neste: d.utloper, engang: 0 })),
  ].sort((a, b) => b.mnd - a.mnd || a.navn.localeCompare(b.navn, "nb"));

  const mnd = rader.reduce((s, r) => s + r.mnd, 0);
  const engang = rader.reduce((s, r) => s + r.engang, 0);
  const perProsjekt = new Map(), perKategori = new Map();
  for (const r of rader) {
    if (!r.mnd) continue;
    perProsjekt.set(r.prosjekt_id || "", (perProsjekt.get(r.prosjekt_id || "") || 0) + r.mnd);
    perKategori.set(r.kategori, (perKategori.get(r.kategori) || 0) + r.mnd);
  }
  const fordeling = (map, navnFn) => [...map].sort((a, b) => b[1] - a[1]).map(([k, v]) => `
    <li><span class="fordeling-navn">${navnFn(k)}</span><span class="fordeling-bar"><span style="width:${mnd ? (v / mnd) * 100 : 0}%"></span></span><b>${kr(v)}</b></li>`).join("")
    || `<li class="muted liten">Ingen faste kostnader ennå.</li>`;

  $("#kost-topp").innerHTML = `
    <div class="card total">
      <span class="muted">Totalt per måned</span>
      <b class="stor">${kr(mnd)}</b>
      <span class="muted">${kr(mnd * 12)} per år${engang ? ` · ${kr(engang)} i engangskostnader` : ""}</span>
    </div>
    <div class="card fordeling"><h3>Per prosjekt</h3><ul>${fordeling(perProsjekt, (id) => id ? esc(prosjekt(id)?.navn || "Slettet prosjekt") : "Generelt")}</ul></div>
    <div class="card fordeling"><h3>Per type</h3><ul>${fordeling(perKategori, (k) => KATEGORI[k])}</ul></div>`;

  $("#kost-tabell").innerHTML = rader.length ? `
    <thead><tr><th>Navn</th><th>Prosjekt</th><th>Type</th><th>Beløp</th><th class="tall">Per måned</th><th>Neste trekk / utløp</th></tr></thead>
    <tbody>${rader.map((r) => `
      <tr data-${r.type}="${r.id}" class="klikkbar">
        <td><b>${esc(r.navn)}</b></td>
        <td>${prosjektPill(r.prosjekt_id)}</td>
        <td>${KATEGORI[r.kategori]}</td>
        <td>${r.belop}</td>
        <td class="tall">${r.mnd ? kr(r.mnd) : "–"}</td>
        <td>${r.neste ? langDato(r.neste) : "–"}</td>
      </tr>`).join("")}</tbody>` :
    `<tbody><tr><td class="tom-rad">Ingen kostnader ennå — trykk <b>+ Ny kostnad</b> for å legge inn abonnementer, API-er og hosting.</td></tr></tbody>`;

  const valutaer = new Set([...D.kostnader.map((k) => k.valuta), ...D.domener.map((d) => d.valuta)]);
  valutaer.delete("NOK");
  $("#kurs-notis").textContent = valutaer.size
    ? `Omregnet til NOK med omtrentlige kurser: ${[...valutaer].map((v) => `1 ${v} = ${KURS[v]} kr`).join(", ")} (kan endres i config.js).`
    : "";
}

const kostFelter = [
  { navn: "navn", label: "Navn", full: true, påkrevd: true, placeholder: "F.eks. Vercel Pro, OpenAI API, Supabase" },
  { navn: "prosjekt_id", label: "Prosjekt", type: "prosjekt" },
  { navn: "kategori", label: "Type", type: "select", valg: [["abonnement", KATEGORI.abonnement], ["api", KATEGORI.api], ["hosting", KATEGORI.hosting], ["annet", KATEGORI.annet]] },
  { navn: "belop", label: "Beløp", type: "number", step: "0.01", påkrevd: true },
  { navn: "valuta", label: "Valuta", type: "select", valg: [["NOK", "NOK"], ["USD", "USD"], ["EUR", "EUR"]] },
  { navn: "intervall", label: "Betales", type: "select", valg: [["maned", "Hver måned"], ["aar", "Hvert år"], ["engang", "Én gang"]] },
  { navn: "neste_betaling", label: "Neste trekk", type: "date" },
  { navn: "notat", label: "Notat", type: "textarea", full: true },
];
function redigerKostnad(k = null) {
  åpneSkjema({
    tittel: k ? "Rediger kostnad" : "Ny kostnad",
    felter: kostFelter,
    verdier: k || { kategori: "abonnement", valuta: "NOK", intervall: "maned" },
    lagre: (rad) => lagreRad("kostnader", rad, k?.id),
    slett: k && (() => slettRad("kostnader", k.id)),
  });
}
$("#ny-kostnad").onclick = () => redigerKostnad();
$("#kost-tabell").onclick = (e) => {
  if (e.target.closest("[data-apne]")) return;
  const tr = e.target.closest("tr");
  if (tr?.dataset.kost) redigerKostnad(D.kostnader.find((k) => k.id === tr.dataset.kost));
  else if (tr?.dataset.domene) redigerDomene(D.domener.find((d) => d.id === tr.dataset.domene));
};

// ---------- Domener ----------
function tegnDomener() {
  const liste = [...D.domener].sort((a, b) => (a.utloper || "9999").localeCompare(b.utloper || "9999"));
  $("#domene-tabell").innerHTML = liste.length ? `
    <thead><tr><th>Domene</th><th>Prosjekt</th><th>Registrar</th><th>Utløper</th><th>Status</th><th class="tall">Pris per år</th></tr></thead>
    <tbody>${liste.map((d) => {
      const dager = d.utloper ? dagerTil(d.utloper) : null;
      let status = `<span class="pill">–</span>`;
      if (dager !== null) {
        if (d.auto_fornyelse) status = `<span class="pill gronn">🔁 Fornyes automatisk</span>`;
        else if (dager < 0) status = `<span class="pill rod">❌ Utløpt</span>`;
        else if (dager <= 7) status = `<span class="pill rod">⚠️ ${dager} d igjen</span>`;
        else if (dager <= DOMENE_VARSEL_DAGER) status = `<span class="pill gul">⏳ ${dager} d igjen</span>`;
        else status = `<span class="pill gronn">✓ ${dager} d igjen</span>`;
      }
      return `
      <tr data-domene="${d.id}" class="klikkbar">
        <td><a href="https://${esc(d.domene)}" target="_blank" rel="noopener noreferrer"><b>${esc(d.domene)}</b></a></td>
        <td>${prosjektPill(d.prosjekt_id)}</td>
        <td>${esc(d.registrar) || "–"}</td>
        <td>${d.utloper ? langDato(d.utloper) : "–"}</td>
        <td>${status}</td>
        <td class="tall">${d.pris_aar ? belopF(d.pris_aar, d.valuta) : "–"}</td>
      </tr>`;
    }).join("")}</tbody>` :
    `<tbody><tr><td class="tom-rad">Ingen domener ennå — legg inn domenene dine, så får du varsel ${DOMENE_VARSEL_DAGER} dager før de går ut.</td></tr></tbody>`;
}

function redigerDomene(d = null) {
  åpneSkjema({
    tittel: d ? "Rediger domene" : "Nytt domene",
    felter: [
      { navn: "domene", label: "Domene", full: true, påkrevd: true, placeholder: "eksempel.no" },
      { navn: "prosjekt_id", label: "Prosjekt", type: "prosjekt" },
      { navn: "registrar", label: "Registrar", placeholder: "Domeneshop, Vercel, Namecheap …" },
      { navn: "utloper", label: "Utløper", type: "date" },
      { navn: "auto_fornyelse", label: "Fornyes automatisk", type: "checkbox" },
      { navn: "pris_aar", label: "Pris per år", type: "number", step: "0.01" },
      { navn: "valuta", label: "Valuta", type: "select", valg: [["NOK", "NOK"], ["USD", "USD"], ["EUR", "EUR"]] },
      { navn: "notat", label: "Notat", type: "textarea", full: true },
    ],
    verdier: d || { valuta: "NOK" },
    lagre: (rad) => {
      rad.domene = rad.domene.toLowerCase().replace(/^https?:\/\//, "").replace(/\/.*$/, "").replace(/^www\./, "");
      return lagreRad("domener", rad, d?.id);
    },
    slett: d && (() => slettRad("domener", d.id)),
  });
}
$("#nytt-domene").onclick = () => redigerDomene();
$("#domene-tabell").onclick = (e) => {
  if (e.target.closest("a, [data-apne]")) return;
  const tr = e.target.closest("tr[data-domene]");
  if (tr) redigerDomene(D.domener.find((d) => d.id === tr.dataset.domene));
};

// ---------- Timer ----------
function tegnTimer() {
  const valgt = $("#timer-prosjekt").value;
  $("#timer-prosjekt").innerHTML = prosjektValg(valgt, "Uten prosjekt");

  const dager = ukeDager(ukeOffset);
  $("#uke-tittel").textContent = `Uke ${ukenummer(dager[0])} · ${kortDato(dager[0])} – ${kortDato(dager[6])}`;
  $("#uke-idag").hidden = ukeOffset === 0;

  const iUka = D.timer.filter((x) => dager.includes(x.dato));
  const total = iUka.reduce((s, x) => s + Number(x.timer), 0);
  const forrige = timerIUke(ukeOffset - 1);
  const mndStart = iDag().slice(0, 7);
  const denneMnd = D.timer.filter((x) => x.dato.startsWith(mndStart)).reduce((s, x) => s + Number(x.timer), 0);
  const aktiveDager = new Set(iUka.map((x) => x.dato)).size;
  const diff = total - forrige;
  $("#timer-stats").innerHTML = [
    ["⏱️", t(total), "denne uka"],
    [diff >= 0 ? "📈" : "📉", (diff >= 0 ? "+" : "−") + t(Math.abs(diff)), "mot uka før"],
    ["📅", aktiveDager, aktiveDager === 1 ? "dag med arbeid" : "dager med arbeid"],
    ["🗓️", t(denneMnd), "denne måneden"],
  ].map(([i, n, tekst]) => `<div class="stat card"><span class="stat-ikon">${i}</span><b>${n}</b><span>${tekst}</span></div>`).join("");

  const ids = [...new Set(iUka.map((x) => x.prosjekt_id || ""))]
    .sort((a, b) => (prosjekt(a)?.navn || "~").localeCompare(prosjekt(b)?.navn || "~", "nb"));
  const sum = (id, dato) => iUka.filter((x) => (x.prosjekt_id || "") === id && (!dato || x.dato === dato)).reduce((s, x) => s + Number(x.timer), 0);
  const dagNavn = ["Man", "Tir", "Ons", "Tor", "Fre", "Lør", "Søn"];
  const idag = iDag();
  const celle = (v) => (v ? t(v).replace(" t", "") : `<span class="muted">·</span>`);

  $("#uke-tabell").innerHTML = ids.length ? `
    <thead><tr><th>Prosjekt</th>${dager.map((d, i) => `<th class="tall ${d === idag ? "idag" : ""}">${dagNavn[i]}<br><span class="muted liten">${tilDato(d).getDate()}.</span></th>`).join("")}<th class="tall">Sum</th></tr></thead>
    <tbody>${ids.map((id) => `<tr><td>${prosjektPill(id || null)}</td>${dager.map((d) => `<td class="tall ${d === idag ? "idag" : ""}">${celle(sum(id, d))}</td>`).join("")}<td class="tall"><b>${t(sum(id))}</b></td></tr>`).join("")}</tbody>
    <tfoot><tr><td><b>Totalt</b></td>${dager.map((d) => `<td class="tall ${d === idag ? "idag" : ""}"><b>${celle(iUka.filter((x) => x.dato === d).reduce((s, x) => s + Number(x.timer), 0))}</b></td>`).join("")}<td class="tall"><b>${t(total)}</b></td></tr></tfoot>` :
    `<tbody><tr><td class="tom-rad">Ingen timer logget denne uka ennå ⏱️</td></tr></tbody>`;

  const sortert = [...iUka].sort((a, b) => b.dato.localeCompare(a.dato) || b.opprettet.localeCompare(a.opprettet));
  $("#timer-liste").innerHTML = sortert.map((x) => `
    <li data-timer="${x.id}">
      <span><b>${t(x.timer)}</b> <span class="muted">${tilDato(x.dato).toLocaleDateString("nb-NO", { weekday: "short", day: "numeric", month: "short" })}</span>${x.notat ? ` – ${esc(x.notat)}` : ""}</span>
      <span class="rad-meta">${prosjektPill(x.prosjekt_id)}
        <button type="button" class="ikonknapp" data-rediger aria-label="Rediger">✎</button>
        <button type="button" class="ikonknapp" data-slett-timer aria-label="Slett">×</button>
      </span>
    </li>`).join("") || `<li class="tom-rad">Ingen registreringer denne uka.</li>`;
}

$("#timer-skjema").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  const rad = { prosjekt_id: f.prosjekt_id.value || null, timer: Number(f.timer.value), dato: f.dato.value, notat: f.notat.value.trim() };
  if (!(await lagreRad("timer", rad))) return;
  toast(`${t(rad.timer)} logget 💪`);
  f.timer.value = ""; f.notat.value = "";
  await last();
};
$("#uke-forrige").onclick = () => { ukeOffset--; tegnTimer(); };
$("#uke-neste").onclick = () => { ukeOffset++; tegnTimer(); };
$("#uke-idag").onclick = () => { ukeOffset = 0; tegnTimer(); };
$("#timer-liste").onclick = async (e) => {
  const li = e.target.closest("li[data-timer]");
  if (!li || e.target.closest("[data-apne]")) return;
  const x = D.timer.find((y) => y.id === li.dataset.timer);
  if (e.target.closest("[data-slett-timer]")) {
    if (await slettRad("timer", x.id)) { toast("Slettet"); await last(); }
  } else if (e.target.closest("[data-rediger]")) {
    åpneSkjema({
      tittel: "Rediger timer",
      felter: [
        { navn: "prosjekt_id", label: "Prosjekt", type: "prosjekt" },
        { navn: "dato", label: "Dato", type: "date", påkrevd: true },
        { navn: "timer", label: "Timer", type: "number", step: "0.25", påkrevd: true },
        { navn: "notat", label: "Notat", full: true },
      ],
      verdier: x,
      lagre: (rad) => lagreRad("timer", rad, x.id),
      slett: () => slettRad("timer", x.id),
    });
  }
};

// ---------- Generisk skjema-dialog ----------
const genDialog = $("#gen-dialog"), gen = $("#gen-skjema");

function feltHtml(f, v) {
  const id = "gf-" + f.navn;
  const verdi = v[f.navn] ?? "";
  const kraft = f.påkrevd ? "required" : "";
  let input;
  if (f.type === "select") {
    input = `<select id="${id}" name="${f.navn}">${f.valg.map(([val, l]) => `<option value="${val}" ${String(verdi) === val ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
  } else if (f.type === "prosjekt") {
    input = `<select id="${id}" name="${f.navn}">${prosjektValg(verdi || "", "Uten prosjekt")}</select>`;
  } else if (f.type === "textarea") {
    input = `<textarea id="${id}" name="${f.navn}" rows="3">${esc(verdi)}</textarea>`;
  } else if (f.type === "checkbox") {
    return `<label class="avkrysning"><input type="checkbox" name="${f.navn}" ${verdi ? "checked" : ""}> ${esc(f.label)}</label>`;
  } else {
    input = `<input id="${id}" name="${f.navn}" type="${f.type || "text"}" value="${esc(verdi)}" ${f.step ? `step="${f.step}" min="0"` : ""} ${f.placeholder ? `placeholder="${esc(f.placeholder)}"` : ""} ${kraft}>`;
  }
  return `<label class="${f.full ? "full" : ""}">${esc(f.label)}${input}</label>`;
}

function åpneSkjema({ tittel, felter, verdier = {}, lagre, slett }) {
  gen.innerHTML = `
    <div class="dialog-hode"><h2>${esc(tittel)}</h2><button type="button" class="lukk" data-lukk aria-label="Lukk">×</button></div>
    <div class="skjema-grid">${felter.map((f) => feltHtml(f, verdier)).join("")}</div>
    <div class="dialog-fot">
      ${slett ? `<button type="button" class="btn fare" data-slett>Slett</button>` : ""}
      <span class="spacer"></span>
      <button type="button" class="btn ghost" data-lukk>Avbryt</button>
      <button class="btn primary">Lagre</button>
    </div>`;
  gen.querySelectorAll("[data-lukk]").forEach((b) => (b.onclick = () => genDialog.close()));
  if (slett) gen.querySelector("[data-slett]").onclick = async () => {
    if (!confirm("Slette dette for godt?")) return;
    if (await slett()) { genDialog.close(); toast("Slettet"); await last(); }
  };
  gen.onsubmit = async (e) => {
    e.preventDefault();
    const rad = {};
    for (const f of felter) {
      const el = gen.elements[f.navn];
      if (f.type === "checkbox") rad[f.navn] = el.checked;
      else if (f.type === "number") rad[f.navn] = el.value === "" ? 0 : Number(el.value);
      else if (f.type === "date" || f.type === "prosjekt") rad[f.navn] = el.value || null;
      else rad[f.navn] = el.value.trim();
    }
    if (await lagre(rad)) { genDialog.close(); toast("Lagret ✔"); await last(); }
  };
  genDialog.showModal();
  gen.querySelector("input:not([type=checkbox]), select, textarea")?.focus();
}
