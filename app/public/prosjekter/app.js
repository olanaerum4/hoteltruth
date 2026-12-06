import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const cfg = window.PROSJEKTER || {};
const KURS = { NOK: 1, USD: 10.5, EUR: 11.7, ...(cfg.kurs || {}) };
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const vis = (id) => {
  for (const s of ["login", "oppsett", "ingen-tilgang", "app"]) $("#" + s).hidden = s !== id;
};

if (!cfg.supabaseUrl || !cfg.supabaseAnonKey) {
  vis("oppsett");
  throw new Error("Supabase er ikke konfigurert i config.js");
}

const sb = createClient(cfg.supabaseUrl, cfg.supabaseAnonKey);

// ---------- Konstanter ----------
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
const FARGER = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#ec4899", "#a855f7", "#14b8a6", "#f97316", "#64748b"];
const FANER = {
  hjem: { navn: "I dag", ikon: "🏠" },
  prosjekter: { navn: "Prosjekter", ikon: "🗂️" },
  todo: { navn: "To do", ikon: "✅" },
  kostnader: { navn: "Kostnader", ikon: "💰" },
  domener: { navn: "Domener", ikon: "🌐" },
  timer: { navn: "Timer", ikon: "⏱️" },
};
const DAGNAVN = ["søndag", "mandag", "tirsdag", "onsdag", "torsdag", "fredag", "lørdag"];

// ---------- Lokale innstillinger ----------
const hent = (k, def) => { try { const v = localStorage.getItem("prosjekter." + k); return v === null ? def : JSON.parse(v); } catch { return def; } };
const husk = (k, v) => { try { v === null ? localStorage.removeItem("prosjekter." + k) : localStorage.setItem("prosjekter." + k, JSON.stringify(v)); } catch {} };

// ---------- Tilstand ----------
let D = { prosjekter: [], oppgaver: [], kostnader: [], domener: [], timer: [], gjort: [] };
let fane = "hjem";
let filter = "alle";
let todoVis = "apne";
let ukeOffset = 0;
let redigerer = null;
let prosjektVisning = hent("visning", "rutenett");
let ukemaal = hent("ukemaal", 10);
let klokke = hent("klokke", null); // { start: ms, prosjekt_id }
let sistLastet = 0;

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
const dagDato = (s) => tilDato(s).toLocaleDateString("nb-NO", { weekday: "short", day: "numeric", month: "short" });
const krF = new Intl.NumberFormat("nb-NO", { style: "currency", currency: "NOK", maximumFractionDigits: 0 });
const kr = (n) => krF.format(Math.round(n || 0));
const belopF = (n, v) => new Intl.NumberFormat("nb-NO", { style: "currency", currency: v, maximumFractionDigits: 2 }).format(n || 0);
const t = (n) => `${Number(n || 0).toLocaleString("nb-NO", { maximumFractionDigits: 2 })} t`;
const tilNok = (belop, valuta) => Number(belop || 0) * (KURS[valuta] ?? 1);
const prosjekt = (id) => D.prosjekter.find((p) => p.id === id);
const norm = (s) => String(s || "").toLowerCase().replace(/æ/g, "ae").replace(/ø/g, "o").replace(/å/g, "a")
  .normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9 ]/g, "");
const flertall = (n, en, flere) => `${n} ${n === 1 ? en : flere}`;

function prosjektPill(id) {
  const p = prosjekt(id);
  if (!p) return `<span class="pill">Generelt</span>`;
  return `<button type="button" class="pill prosjekt-pill" data-apne="${p.id}" style="--farge:${esc(p.farge)}">${esc(p.navn)}</button>`;
}

function prosjektValg(valgt = "", tomTekst = "Uten prosjekt") {
  const aktive = D.prosjekter.filter((p) => p.status !== "arkivert" || p.id === valgt).sort((a, b) => a.navn.localeCompare(b.navn, "nb"));
  return `<option value="">${tomTekst}</option>` +
    aktive.map((p) => `<option value="${p.id}" ${p.id === valgt ? "selected" : ""}>${esc(p.navn)}</option>`).join("");
}

function toast(tekst, valg = {}) {
  if (valg === true) valg = { feil: true };
  const el = $("#toast");
  el.innerHTML = `<span>${esc(tekst)}</span>`;
  if (valg.handling) {
    const b = document.createElement("button");
    b.textContent = valg.handling;
    b.onclick = () => { el.hidden = true; valg.gjør(); };
    el.append(b);
  }
  el.className = "toast" + (valg.feil ? " feil" : "");
  el.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (el.hidden = true), valg.handling ? 6000 : 2800);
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
  if (dager <= 7) return { tekst: `⏰ ${dagDato(frist)}`, klasse: "gul" };
  return { tekst: `📅 ${kortDato(frist)}`, klasse: "" };
}

function varighet(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sek = s % 60;
  return h ? `${h}:${z(m)}:${z(sek)}` : `${m}:${z(sek)}`;
}

// Kostnader: alt regnes om til NOK per måned
function kostPerMnd(k) {
  const nok = tilNok(k.belop, k.valuta);
  return k.intervall === "maned" ? nok : k.intervall === "aar" ? nok / 12 : 0;
}
const domenePerMnd = (d) => tilNok(d.pris_aar, d.valuta) / 12;
const totalPerMnd = () => D.kostnader.reduce((s, k) => s + kostPerMnd(k), 0) + D.domener.reduce((s, d) => s + domenePerMnd(d), 0);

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
function streak() {
  const har = new Set(D.timer.map((x) => x.dato));
  const d = tilDato(iDag());
  if (!har.has(isoDato(d))) d.setDate(d.getDate() - 1);
  let n = 0;
  while (har.has(isoDato(d))) { n++; d.setDate(d.getDate() - 1); }
  return n;
}

const domeneVarsel = (d) => d.utloper && !d.auto_fornyelse && dagerTil(d.utloper) <= DOMENE_VARSEL_DAGER;

// ---------- Smart hurtiglegging («#prosjekt fredag») ----------
function finnProsjekt(tag) {
  const n = norm(tag).replace(/ /g, "");
  if (!n) return null;
  const ps = [...D.prosjekter].sort((a, b) => (a.status === "arkivert") - (b.status === "arkivert"));
  const navn = (p) => norm(p.navn).replace(/ /g, "");
  return ps.find((p) => navn(p) === n) || ps.find((p) => navn(p).startsWith(n)) ||
    ps.find((p) => navn(p).includes(n)) || ps.find((p) => p.tagger.some((tg) => norm(tg) === n)) || null;
}

function parseOppgave(tekst) {
  let rest = ` ${tekst} `;
  let prosjekt_id = null, frist = null;
  rest = rest.replace(/(^|\s)#([^\s#]+)/g, (m, før, tag) => {
    const p = !prosjekt_id && finnProsjekt(tag);
    if (p) { prosjekt_id = p.id; return før; }
    return m;
  });
  const idag = tilDato(iDag());
  const pluss = (n) => { const d = new Date(idag); d.setDate(d.getDate() + Number(n)); return isoDato(d); };
  const slutt = "(?=[\\s.,!?]|$)";
  const pre = "(^|\\s)(?:innen |til |på )?";
  const regler = [
    [new RegExp(pre + "overimorgen" + slutt, "i"), () => pluss(2)],
    [new RegExp(pre + "i ?morgen" + slutt, "i"), () => pluss(1)],
    [new RegExp(pre + "i ?dag" + slutt, "i"), () => pluss(0)],
    [new RegExp(pre + "neste uke" + slutt, "i"), () => pluss(7 - ((idag.getDay() + 6) % 7))],
    [new RegExp("(^|\\s)om (\\d{1,3}) dag(?:er)?" + slutt, "i"), (m) => pluss(m[2])],
    [new RegExp("(^|\\s)om (\\d{1,2}) uker?" + slutt, "i"), (m) => pluss(7 * m[2])],
    [new RegExp(pre + "(mandag|tirsdag|onsdag|torsdag|fredag|lørdag|søndag)" + slutt, "i"), (m) => {
      let diff = (DAGNAVN.indexOf(m[2].toLowerCase()) - idag.getDay() + 7) % 7;
      return pluss(diff === 0 ? 7 : diff);
    }],
    [/(^|\s)(?:innen |til |den )?(\d{1,2})\.(\d{1,2})(?:\.(\d{4}|\d{2}))?(?=[\s,!?]|\.(?:\s|$)|$)/, (m) => {
      const dag = +m[2], mnd = +m[3];
      let år = m[4] ? (m[4].length === 2 ? 2000 + +m[4] : +m[4]) : idag.getFullYear();
      let d = new Date(år, mnd - 1, dag);
      if (d.getMonth() !== mnd - 1 || d.getDate() !== dag) return null;
      if (!m[4] && d < idag) d = new Date(år + 1, mnd - 1, dag);
      return isoDato(d);
    }],
  ];
  for (const [re, fn] of regler) {
    const m = rest.match(re);
    if (!m) continue;
    const dato = fn(m);
    if (!dato) continue;
    frist = dato;
    rest = rest.replace(m[0], m[1] || " ");
    break;
  }
  const renset = rest.replace(/\s+/g, " ").trim();
  return { tekst: renset || tekst.trim(), prosjekt_id, frist };
}

function koblHint(input, hint) {
  const oppdater = () => {
    const r = parseOppgave(input.value);
    const p = prosjekt(r.prosjekt_id);
    hint.innerHTML = [
      p ? `<span class="pill prosjekt-pill" style="--farge:${esc(p.farge)}">📁 ${esc(p.navn)}</span>` : "",
      r.frist ? `<span class="pill">📅 ${dagDato(r.frist)}</span>` : "",
    ].join("");
    hint.classList.toggle("synlig", !!(p || r.frist));
  };
  input.addEventListener("input", oppdater);
  return oppdater;
}

// ---------- Konfetti 🎉 ----------
function konfetti(antall = 140) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const c = document.createElement("canvas");
  c.className = "konfetti";
  document.body.append(c);
  const ctx = c.getContext("2d"), dpr = devicePixelRatio || 1, W = innerWidth, H = innerHeight;
  c.width = W * dpr; c.height = H * dpr; ctx.scale(dpr, dpr);
  const biter = Array.from({ length: antall }, () => ({
    x: W / 2 + (Math.random() - 0.5) * W * 0.25, y: H * 0.3,
    vx: (Math.random() - 0.5) * 14, vy: -Math.random() * 13 - 4,
    r: Math.random() * 6 + 5, f: FARGER[Math.floor(Math.random() * 8)],
    rot: Math.random() * 6, vr: (Math.random() - 0.5) * 0.3,
  }));
  const t0 = performance.now(), varig = 2300;
  (function steg(nå) {
    const dt = nå - t0;
    ctx.clearRect(0, 0, W, H);
    for (const b of biter) {
      b.vy += 0.32; b.vx *= 0.99; b.x += b.vx; b.y += b.vy; b.rot += b.vr;
      ctx.save(); ctx.translate(b.x, b.y); ctx.rotate(b.rot);
      ctx.globalAlpha = Math.max(0, 1 - dt / varig); ctx.fillStyle = b.f;
      ctx.fillRect(-b.r / 2, -b.r / 4, b.r, b.r / 2); ctx.restore();
    }
    if (dt < varig) requestAnimationFrame(steg); else c.remove();
  })(t0);
}

// ---------- Tema ----------
function settTema(tema) {
  husk("tema", tema === "auto" ? null : tema);
  if (tema === "auto") delete document.documentElement.dataset.tema;
  else document.documentElement.dataset.tema = tema;
  $$("#tema-valg button").forEach((b) => b.classList.toggle("valgt", b.dataset.tema === tema));
}
const gjeldendeTema = () => document.documentElement.dataset.tema || "auto";
settTema(gjeldendeTema());
$("#tema-valg").onclick = (e) => { const b = e.target.closest("[data-tema]"); if (b) settTema(b.dataset.tema); };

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
  $("#liste").innerHTML = Array.from({ length: 3 }, () => `<div class="card skjelett"></div>`).join("");
  velgFane((location.hash || "#hjem").slice(1), false);
  $("#timer-skjema").dato.value = iDag();
  $("#ukemaal").value = ukemaal;
  oppdaterKlokke();
  await last();
}

// ---------- Data ----------
async function last() {
  const tabeller = ["prosjekter", "oppgaver", "kostnader", "domener", "timer", "gjort"];
  const svar = await Promise.all(tabeller.map((tb) => sb.from(tb).select("*").order("opprettet")));
  const feil = svar.find((r) => r.error);
  if (feil) return toast("Kunne ikke hente data: " + feil.error.message, true);
  tabeller.forEach((tb, i) => (D[tb] = svar[i].data));
  sistLastet = Date.now();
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
async function slettMedAngre(tabell, rad, tekst) {
  if (!(await slettRad(tabell, rad.id))) return false;
  D[tabell] = D[tabell].filter((x) => x.id !== rad.id);
  tegnAlt();
  toast(tekst, {
    handling: "Angre",
    gjør: async () => {
      const { error } = await sb.from(tabell).insert(rad);
      if (error) return toast("Kunne ikke gjenopprette: " + error.message, true);
      await last();
      toast("Gjenopprettet ↩");
    },
  });
  return true;
}

function tegnAlt() {
  tegnVarsler();
  tegnHjem();
  tegnHjemGjort();
  tegnProsjekter();
  tegnTodo();
  tegnKostnader();
  tegnDomener();
  tegnTimer();
  if (redigerer && $("#dialog").open) { tegnOppgaver(); tegnGjort(); }
  oppdaterKlokke();
}

// Hent nye data når du kommer tilbake til fanen (f.eks. etter å ha brukt mobilen)
document.addEventListener("visibilitychange", () => {
  if (document.hidden || $("#app").hidden || document.querySelector("dialog[open]")) return;
  if (Date.now() - sistLastet > 30_000) last();
});

// ---------- Faner ----------
function velgFane(navn, oppdaterHash = true) {
  if (!FANER[navn]) navn = "hjem";
  fane = navn;
  $$("#faner .fane").forEach((b) => b.classList.toggle("valgt", b.dataset.fane === navn));
  $$(".visning").forEach((v) => (v.hidden = v.id !== "v-" + navn));
  if (oppdaterHash && location.hash !== "#" + navn) history.pushState(null, "", "#" + navn);
  tegnVarsler();
  window.scrollTo({ top: 0 });
}
window.addEventListener("popstate", () => velgFane((location.hash || "#hjem").slice(1), false));
window.addEventListener("hashchange", () => velgFane((location.hash || "#hjem").slice(1), false));
$("#faner").onclick = (e) => {
  const b = e.target.closest("[data-fane]");
  if (b) velgFane(b.dataset.fane);
};

// Klikk hvor som helst
document.addEventListener("click", (e) => {
  const åpneP = e.target.closest("[data-apne]");
  if (åpneP && !åpneP.closest("dialog")) return åpne(prosjekt(åpneP.dataset.apne));
  const tilFane = e.target.closest("[data-gaa-til]");
  if (tilFane) return velgFane(tilFane.dataset.gaaTil);
  const startK = e.target.closest("[data-start-klokke]");
  if (startK) { e.stopPropagation(); return startKlokkeFor(startK.dataset.startKlokke || null); }
  if (!e.target.closest(".meny-wrap")) $("#meny").hidden = true;
});

// ---------- Varsler ----------
function tegnVarsler() {
  const v = [];
  for (const d of D.domener) {
    if (!d.utloper) continue;
    const dager = dagerTil(d.utloper);
    if (dager < 0 && !d.auto_fornyelse) v.push(["rod", `🌐 <b>${esc(d.domene)}</b> gikk ut ${langDato(d.utloper)}!`, "domener"]);
    else if (domeneVarsel(d)) v.push([dager <= 7 ? "rod" : "gul", `🌐 <b>${esc(d.domene)}</b> går ut om ${flertall(dager, "dag", "dager")} (${langDato(d.utloper)}) og fornyes ikke automatisk`, "domener"]);
  }
  for (const k of D.kostnader) {
    const n = nesteBetaling(k);
    if (!n) continue;
    const dager = dagerTil(n);
    if (dager >= 0 && dager <= 7 && k.intervall !== "maned")
      v.push(["info", `💳 <b>${esc(k.navn)}</b> trekkes ${dager === 0 ? "i dag" : `om ${dager} d`}: ${belopF(k.belop, k.valuta)}`, "kostnader"]);
  }
  const forfalt = D.oppgaver.filter((o) => !o.ferdig && o.frist && dagerTil(o.frist) < 0).length;
  if (forfalt) v.push(["gul", `✅ ${flertall(forfalt, "oppgave har", "oppgaver har")} passert fristen`, "todo"]);

  const el = $("#varsler");
  el.hidden = !v.length || fane === "hjem";
  el.innerHTML = v.map(([k, tekst, f]) => `<button class="varsel ${k}" data-gaa-til="${f}"><span>${tekst}</span><span class="pil">→</span></button>`).join("");

  const åpneOppg = D.oppgaver.filter((o) => !o.ferdig).length;
  $("#todo-teller").hidden = !åpneOppg;
  $("#todo-teller").textContent = åpneOppg;
  const domVarsler = D.domener.filter((d) => domeneVarsel(d)).length;
  $("#domene-teller").hidden = !domVarsler;
  $("#domene-teller").textContent = domVarsler;
}

// ---------- I dag ----------
function hilsen() {
  const h = new Date().getHours();
  if (h < 5) return "God natt";
  if (h < 10) return "God morgen";
  if (h < 12) return "God formiddag";
  if (h < 18) return "God ettermiddag";
  if (h < 23) return "God kveld";
  return "God natt";
}

function oppgaveGrupper(liste, medFerdige = false) {
  const g = { forfalt: [], idag: [], imorgen: [], uke: [], senere: [], uten: [], ferdige: [] };
  for (const o of liste) {
    if (o.ferdig) { if (medFerdige) g.ferdige.push(o); continue; }
    if (!o.frist) { g.uten.push(o); continue; }
    const d = dagerTil(o.frist);
    if (d < 0) g.forfalt.push(o); else if (d === 0) g.idag.push(o); else if (d === 1) g.imorgen.push(o);
    else if (d <= 7) g.uke.push(o); else g.senere.push(o);
  }
  return [
    ["⚠️ Forfalt", "rod", g.forfalt], ["📌 I dag", "", g.idag], ["🌅 I morgen", "", g.imorgen],
    ["📆 Neste 7 dager", "", g.uke], ["🗓️ Senere", "", g.senere], ["📥 Uten frist", "", g.uten], ["✅ Ferdige", "dempet", g.ferdige],
  ].filter(([, , l]) => l.length).map(([tittel, klasse, l]) => [tittel, klasse, sorterOppgaver(l)]);
}

function tegnHjem() {
  const nå = new Date();
  $("#helt-dato").textContent = nå.toLocaleDateString("nb-NO", { weekday: "long", day: "numeric", month: "long" });
  $("#helt-hilsen").textContent = `${hilsen()} 👋`;
  const åpneOppg = D.oppgaver.filter((o) => !o.ferdig);
  const idag = åpneOppg.filter((o) => o.frist && dagerTil(o.frist) === 0).length;
  const forfalt = åpneOppg.filter((o) => o.frist && dagerTil(o.frist) < 0).length;
  const uke = timerIUke(0);
  const deler = [];
  if (idag) deler.push(`<b>${flertall(idag, "oppgave", "oppgaver")}</b> i dag`);
  if (forfalt) deler.push(`<b class="rod-tekst">${forfalt} forfalt</b>`);
  deler.push(`<b>${t(uke)}</b> logget denne uka`);
  $("#helt-oppsummering").innerHTML = (idag || forfalt ? "Du har " : "Ingenting som haster i dag ☕ · ") + deler.join(" · ");

  // Kom i gang
  $("#kom-i-gang").innerHTML = D.prosjekter.length ? "" : `
    <div class="card kom-i-gang">
      <h2>✨ Velkommen! Slik kommer du i gang</h2>
      <div class="steg">
        <button class="steg-kort" data-handling="nytt-prosjekt"><b>1</b><span>🗂️ Legg inn første prosjekt</span></button>
        <button class="steg-kort" data-handling="ny-kostnad"><b>2</b><span>💰 Legg til abonnementer og API-er</span></button>
        <button class="steg-kort" data-handling="nytt-domene"><b>3</b><span>🌐 Legg inn domenene dine</span></button>
        <button class="steg-kort" data-handling="hjelp"><b>4</b><span>⌨️ Lær hurtigtastene (⌘K)</span></button>
      </div>
    </div>`;

  // Oppgaver
  const grupper = oppgaveGrupper(åpneOppg).filter(([tittel]) => !tittel.includes("Senere") && !tittel.includes("Uten frist"));
  const resten = åpneOppg.length - grupper.reduce((s, [, , l]) => s + l.length, 0);
  $("#hjem-oppgaver").innerHTML = `
    <div class="panel-hode"><h2>Å gjøre</h2><button class="lenkeknapp" data-gaa-til="todo">Alle oppgaver →</button></div>
    ${grupper.map(([tittel, klasse, l]) => `
      <h3 class="gruppe-tittel ${klasse}">${tittel} <span>${l.length}</span></h3>
      <ul class="liste">${l.map((o) => oppgaveRad(o, true)).join("")}</ul>`).join("") ||
      `<div class="tom-panel"><span>🌴</span><p>Ingen oppgaver med frist den neste uka.</p></div>`}
    ${resten > 0 ? `<p class="muted liten">+ ${flertall(resten, "oppgave", "oppgaver")} uten frist eller senere</p>` : ""}`;

  // Uka
  const andel = Math.min(1, uke / (ukemaal || 1));
  const s = streak();
  $("#hjem-uke").innerHTML = `
    <div class="panel-hode"><h2>Denne uka</h2><button class="lenkeknapp" data-gaa-til="timer">Timer →</button></div>
    <div class="uke-tall"><b>${t(uke)}</b><span class="muted">av ${t(ukemaal)} mål</span></div>
    <div class="maaler ${andel >= 1 ? "nådd" : ""}" role="meter" aria-valuemin="0" aria-valuemax="${ukemaal}" aria-valuenow="${uke}" aria-label="Timer denne uka mot ukemål"><span style="width:${andel * 100}%"></span></div>
    <div class="uke-rad">
      <span>${s ? `🔥 <b>${flertall(s, "dag", "dager")}</b> på rad` : "🌱 Logg tid i dag for å starte en streak"}</span>
      ${andel >= 1 ? `<span class="pill gronn">🎯 Mål nådd!</span>` : `<span class="muted liten">${t(Math.max(0, ukemaal - uke))} igjen</span>`}
    </div>
    <button class="btn ${klokke ? "fare" : "primary"} bred" id="hjem-klokke">${klokke ? "⏹ Stopp klokka" : "▶ Start stoppeklokke"}</button>`;
  $("#hjem-klokke").onclick = klokkeKlikk;

  // Fokus
  const fokus = D.prosjekter.filter((p) => p.status === "aktiv")
    .sort((a, b) => a.prioritet - b.prioritet || new Date(b.oppdatert) - new Date(a.oppdatert)).slice(0, 4);
  $("#hjem-fokus").innerHTML = `
    <div class="panel-hode"><h2>Fokus</h2><button class="lenkeknapp" data-gaa-til="prosjekter">Prosjekter →</button></div>
    ${fokus.map((p) => {
      const åpneP = D.oppgaver.filter((o) => o.prosjekt_id === p.id && !o.ferdig).length;
      return `
      <div class="fokus-rad" data-apne="${p.id}" style="--farge:${esc(p.farge)}">
        <span class="prikk"></span>
        <div class="fokus-tekst"><b>${esc(p.navn)}</b><span class="muted">${p.neste_steg ? "→ " + esc(p.neste_steg) : åpneP ? flertall(åpneP, "åpen oppgave", "åpne oppgaver") : "Legg til et neste steg"}</span></div>
        <button class="ikon-btn rund" data-start-klokke="${p.id}" title="Start klokke for ${esc(p.navn)}" aria-label="Start klokke for ${esc(p.navn)}">▶</button>
      </div>`;
    }).join("") || `<div class="tom-panel"><span>🎯</span><p>Ingen aktive prosjekter ennå.</p></div>`}`;

  // Kommer snart
  const snart = [];
  for (const d of D.domener) if (d.utloper && !d.auto_fornyelse && dagerTil(d.utloper) <= 60) snart.push([d.utloper, "🌐", `${esc(d.domene)} går ut`, "domener"]);
  for (const k of D.kostnader) { const n = nesteBetaling(k); if (n && dagerTil(n) >= 0 && dagerTil(n) <= 30) snart.push([n, "💳", `${esc(k.navn)} · ${belopF(k.belop, k.valuta)}`, "kostnader"]); }
  for (const p of D.prosjekter) if (p.frist && !["ferdig", "arkivert"].includes(p.status) && dagerTil(p.frist) <= 30) snart.push([p.frist, "🏁", `Frist: ${esc(p.navn)}`, "prosjekter"]);
  snart.sort((a, b) => a[0].localeCompare(b[0]));
  $("#hjem-snart").innerHTML = `
    <div class="panel-hode"><h2>Kommer snart</h2></div>
    ${snart.slice(0, 6).map(([dato, ikon, tekst, f]) => {
      const dager = dagerTil(dato);
      return `<button class="snart-rad" data-gaa-til="${f}"><span>${ikon}</span><span class="snart-tekst">${tekst}</span>
        <span class="pill ${dager < 0 ? "rod" : dager <= 7 ? "gul" : ""}">${dager < 0 ? "passert" : dager === 0 ? "i dag" : dager === 1 ? "i morgen" : `om ${dager} d`}</span></button>`;
    }).join("") || `<div class="tom-panel"><span>😌</span><p>Ingen trekk, frister eller domener de neste 30 dagene.</p></div>`}`;
}

function tegnHjemGjort() {
  const siste = [...D.gjort].sort((a, b) => b.dato.localeCompare(a.dato) || b.opprettet.localeCompare(a.opprettet)).slice(0, 5);
  const uke = ukeDager(0);
  const iUka = D.gjort.filter((g) => uke.includes(g.dato)).length;
  $("#hjem-gjort").innerHTML = `
    <div class="panel-hode"><h2>Har gjort</h2>${iUka ? `<span class="pill gronn">${iUka} denne uka</span>` : ""}</div>
    ${siste.map((g) => `<div class="snart-rad statisk"><span>✅</span><span class="snart-tekst">${esc(g.tekst)}</span>${prosjektPill(g.prosjekt_id)}<span class="gjort-dag">${g.dato === iDag() ? "i dag" : kortDato(g.dato)}</span></div>`).join("") ||
      `<div class="tom-panel"><span>📝</span><p>Ingenting logget ennå. Hak av en oppgave, eller logg noe på et prosjekt.</p></div>`}`;
}

const oppdaterHjemHint = koblHint($("#hjem-input"), $("#hjem-hint"));
$("#hjem-skjema").onsubmit = async (e) => {
  e.preventDefault();
  if (await leggTilSmart($("#hjem-input").value)) { $("#hjem-input").value = ""; oppdaterHjemHint(); }
};
$("#kom-i-gang").onclick = (e) => {
  const h = e.target.closest("[data-handling]")?.dataset.handling;
  if (h === "nytt-prosjekt") åpne();
  if (h === "ny-kostnad") redigerKostnad();
  if (h === "nytt-domene") redigerDomene();
  if (h === "hjelp") $("#hjelp").showModal();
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

function søkTreff(p, q) {
  if (!q) return true;
  return norm([p.navn, p.beskrivelse, p.neste_steg, p.notater, p.tagger.join(" ")].join(" ")).includes(norm(q));
}

function tegnProsjekter() {
  const q = $("#sok").value.trim();
  const tavle = prosjektVisning === "tavle";
  $$("#visningsvalg button").forEach((b) => b.classList.toggle("valgt", b.dataset.vis === prosjektVisning));
  $$("#filter .chip").forEach((c) => (c.hidden = tavle));

  const tell = (st) => D.prosjekter.filter((p) => p.status === st).length;
  const åpneOppg = D.oppgaver.filter((o) => !o.ferdig).length;
  $("#stats").innerHTML = [
    ["🚀", tell("aktiv"), "aktive", "prosjekter"],
    ["💡", tell("ide"), "idéer", "prosjekter"],
    ["📝", åpneOppg, "åpne oppgaver", "todo"],
    ["💰", kr(totalPerMnd()), "per måned", "kostnader"],
    ["⏱️", t(timerIUke(0)), "denne uka", "timer"],
  ].map(([i, n, tekst, f]) => `<button class="stat card" ${f !== "prosjekter" ? `data-gaa-til="${f}"` : ""}><span class="stat-ikon">${i}</span><b>${n}</b><span>${tekst}</span></button>`).join("");

  $("#liste").hidden = tavle;
  $("#tavle").hidden = !tavle;
  if (tavle) {
    tegnTavle(D.prosjekter.filter((p) => søkTreff(p, q)));
    $("#tom").hidden = true;
    return;
  }
  const treff = D.prosjekter.filter((p) => (filter === "alle" ? p.status !== "arkivert" : p.status === filter) && søkTreff(p, q));
  $("#liste").innerHTML = sorter(treff).map(kort).join("");
  $("#tom").hidden = treff.length > 0;
  $("#tom").innerHTML = D.prosjekter.length
    ? `<span>🔍</span><p>Ingen prosjekter matcher her.</p>`
    : `<span>🗂️</span><p>Ingen prosjekter ennå.</p><button class="btn primary" onclick="document.querySelector('#nytt').click()">+ Lag ditt første prosjekt</button>`;
}

const antallGjort = (id) => D.gjort.filter((g) => g.prosjekt_id === id).length;

function kort(p) {
  const st = STATUS[p.status];
  const mine = D.oppgaver.filter((o) => o.prosjekt_id === p.id);
  const ferdige = mine.filter((o) => o.ferdig).length;
  const frist = fristInfo(p.frist);
  const lenke = tryggUrl(p.lenke), repo = tryggUrl(p.repo);
  const kost = prosjektKostnad(p.id);
  const uke = timerIUke(0, p.id);
  const domVarsel = D.domener.some((d) => d.prosjekt_id === p.id && domeneVarsel(d));
  const går = klokke && klokke.prosjekt_id === p.id;
  return `
  <article class="card prosjekt ${går ? "klokke-aktiv" : ""}" data-id="${p.id}" style="--farge:${esc(p.farge)}" tabindex="0">
    <div class="kort-topp">
      <span class="prosjekt-ikon">${esc(p.navn.slice(0, 1).toUpperCase())}</span>
      <h3>${esc(p.navn)}</h3>
      <span class="badge st-${p.status}">${st.ikon} ${st.navn}</span>
    </div>
    ${p.beskrivelse ? `<p class="beskrivelse">${esc(p.beskrivelse)}</p>` : ""}
    ${p.neste_steg ? `<p class="neste"><span>Neste:</span> ${esc(p.neste_steg)}</p>` : ""}
    ${mine.length ? `<div class="fremdrift-rad"><div class="fremdrift" title="${ferdige} av ${mine.length} oppgaver"><div style="width:${(ferdige / mine.length) * 100}%"></div></div>
      <span class="muted liten">${ferdige}/${mine.length}</span></div>` : ""}
    <div class="meta">
      ${p.prioritet === 1 ? `<span class="pill rod">${PRIO[1]}</span>` : ""}
      ${frist ? `<span class="pill ${frist.klasse}">${frist.tekst}</span>` : ""}
      ${domVarsel ? `<span class="pill rod">🌐 Domene går ut snart</span>` : ""}
      ${kost ? `<span class="pill">💰 ${kr(kost)}/mnd</span>` : ""}
      ${uke ? `<span class="pill">⏱️ ${t(uke)} denne uka</span>` : ""}
      ${antallGjort(p.id) ? `<span class="pill gronn">✓ ${antallGjort(p.id)} gjort</span>` : ""}
      ${p.tagger.map((tg) => `<span class="pill tag">#${esc(tg)}</span>`).join("")}
    </div>
    <div class="kort-fot">
      ${lenke ? `<a href="${esc(lenke)}" target="_blank" rel="noopener noreferrer">🌐 ${esc(vert(lenke))}</a>` : ""}
      ${repo ? `<a href="${esc(repo)}" target="_blank" rel="noopener noreferrer">💻 Repo</a>` : ""}
      <span class="spacer"></span>
      <span class="muted liten">${relativTid(p.oppdatert)}</span>
      <button class="ikon-btn rund ${går ? "går" : ""}" data-start-klokke="${p.id}" title="${går ? "Klokka går" : "Start klokke"}" aria-label="Start klokke for ${esc(p.navn)}">${går ? "⏱" : "▶"}</button>
    </div>
  </article>`;
}

// Kanban-tavle med dra og slipp
function tegnTavle(liste) {
  const kolonner = filter === "arkivert" ? ["arkivert"] : ["ide", "aktiv", "pause", "ferdig"];
  $("#tavle").innerHTML = kolonner.map((st) => {
    const ps = sorter(liste.filter((p) => p.status === st));
    return `
    <div class="kolonne" data-status="${st}">
      <div class="kolonne-hode"><span>${STATUS[st].ikon} ${STATUS[st].navn}</span><b>${ps.length}</b></div>
      <div class="kolonne-kort">
        ${ps.map((p) => {
          const åpneP = D.oppgaver.filter((o) => o.prosjekt_id === p.id && !o.ferdig).length;
          const frist = fristInfo(p.frist);
          return `
          <div class="mini-kort" draggable="true" data-id="${p.id}" style="--farge:${esc(p.farge)}" tabindex="0">
            <b>${esc(p.navn)}</b>
            ${p.neste_steg ? `<span class="muted liten">→ ${esc(p.neste_steg)}</span>` : ""}
            <div class="meta">
              ${p.prioritet === 1 ? `<span class="pill rod">🔥</span>` : ""}
              ${frist ? `<span class="pill ${frist.klasse}">${frist.tekst}</span>` : ""}
              ${åpneP ? `<span class="pill">📝 ${åpneP}</span>` : ""}
            </div>
          </div>`;
        }).join("") || `<div class="kolonne-tom">Dra et prosjekt hit</div>`}
      </div>
    </div>`;
  }).join("");
}

let draId = null;
$("#tavle").addEventListener("dragstart", (e) => {
  const k = e.target.closest(".mini-kort");
  if (!k) return;
  draId = k.dataset.id;
  e.dataTransfer.setData("text/plain", draId);
  e.dataTransfer.effectAllowed = "move";
  requestAnimationFrame(() => k.classList.add("drar"));
});
$("#tavle").addEventListener("dragend", () => { $$(".mini-kort.drar, .kolonne.over").forEach((x) => x.classList.remove("drar", "over")); });
$("#tavle").addEventListener("dragover", (e) => {
  const kol = e.target.closest(".kolonne");
  if (!kol || !draId) return;
  e.preventDefault();
  $$(".kolonne.over").forEach((x) => x !== kol && x.classList.remove("over"));
  kol.classList.add("over");
});
$("#tavle").addEventListener("drop", async (e) => {
  const kol = e.target.closest(".kolonne");
  if (!kol || !draId) return;
  e.preventDefault();
  const p = prosjekt(draId);
  draId = null;
  const status = kol.dataset.status;
  if (!p || p.status === status) return tegnProsjekter();
  const før = p.status;
  p.status = status;
  p.oppdatert = new Date().toISOString();
  tegnAlt();
  const { error } = await sb.from("prosjekter").update({ status }).eq("id", p.id);
  if (error) { p.status = før; tegnAlt(); return toast("Kunne ikke flytte: " + error.message, true); }
  if (status === "ferdig") { konfetti(); toast(`🎉 «${p.navn}» er ferdig – godt jobba!`); }
  else toast(`${STATUS[status].ikon} «${p.navn}» flyttet til ${STATUS[status].navn.toLowerCase()}`, {
    handling: "Angre", gjør: async () => { await sb.from("prosjekter").update({ status: før }).eq("id", p.id); await last(); },
  });
});
$("#tavle").addEventListener("click", (e) => {
  const k = e.target.closest(".mini-kort");
  if (k) åpne(prosjekt(k.dataset.id));
});
$("#visningsvalg").onclick = (e) => {
  const b = e.target.closest("[data-vis]");
  if (!b) return;
  prosjektVisning = b.dataset.vis;
  husk("visning", prosjektVisning);
  tegnProsjekter();
};

$("#filter").onclick = (e) => {
  const b = e.target.closest("[data-status]");
  if (!b) return;
  filter = b.dataset.status;
  $$("#filter .chip").forEach((c) => c.classList.toggle("valgt", c === b));
  tegnProsjekter();
};
$("#sok").oninput = tegnProsjekter;
$("#sortering").onchange = tegnProsjekter;

// ---------- Prosjekt-dialog ----------
const dialog = $("#dialog"), skjema = $("#skjema");

$("#fargevalg").innerHTML = FARGER.map((f) => `<button type="button" class="farge" data-farge="${f}" style="--farge:${f}" aria-label="Velg farge ${f}"></button>`).join("");
$("#fargevalg").onclick = (e) => {
  const b = e.target.closest("[data-farge]");
  if (!b) return;
  skjema.farge.value = b.dataset.farge;
  oppdaterFargevalg();
};
skjema.farge.oninput = oppdaterFargevalg;
function oppdaterFargevalg() {
  $("#dialog-prikk").style.background = skjema.farge.value;
  $$("#fargevalg .farge").forEach((b) => b.classList.toggle("valgt", b.dataset.farge.toLowerCase() === skjema.farge.value.toLowerCase()));
}

function åpne(p = null) {
  if (!p && arguments.length && arguments[0] !== null) return;
  redigerer = p?.id ?? null;
  skjema.reset();
  $("#dialog-tittel").textContent = p ? p.navn : "Nytt prosjekt";
  $("#slett").hidden = !p;
  $("#dialog-klokke").hidden = !p;
  $("#oppgave-seksjon").hidden = !p;
  const brukt = new Set(D.prosjekter.map((x) => x.farge));
  const v = p || { status: "aktiv", prioritet: 2, farge: FARGER.find((f) => !brukt.has(f)) || FARGER[0], tagger: [] };
  for (const k of ["navn", "beskrivelse", "status", "prioritet", "neste_steg", "lenke", "repo", "notater", "farge"]) {
    if (v[k] !== undefined) skjema[k].value = v[k];
  }
  skjema.frist.value = v.frist || "";
  skjema.tagger.value = (v.tagger || []).join(", ");
  oppdaterFargevalg();
  const sm = $("#prosjekt-sammendrag");
  sm.hidden = !p;
  if (p) {
    const totalt = D.timer.filter((x) => x.prosjekt_id === p.id).reduce((s, x) => s + Number(x.timer), 0);
    const doms = D.domener.filter((d) => d.prosjekt_id === p.id);
    sm.innerHTML = [
      `<span class="pill">💰 ${kr(prosjektKostnad(p.id))}/mnd</span>`,
      `<span class="pill">⏱️ ${t(timerIUke(0, p.id))} denne uka</span>`,
      `<span class="pill">Σ ${t(totalt)} totalt</span>`,
      ...doms.map((d) => `<span class="pill">🌐 ${esc(d.domene)}</span>`),
      `<span class="pill muted">Opprettet ${langDato(p.opprettet.slice(0, 10))}</span>`,
    ].join("");
    $("#dialog-klokke").textContent = klokke?.prosjekt_id === p.id ? "⏹ Stopp klokka" : "▶ Start klokke";
  }
  tegnOppgaver();
  tegnGjort();
  $("#ny-gjort-dato").value = iDag();
  dialog.showModal();
  if (!p) skjema.navn.focus();
}

$("#nytt").onclick = () => åpne();
$("#liste").onclick = (e) => {
  if (e.target.closest("a, [data-start-klokke]")) return;
  const k = e.target.closest(".prosjekt");
  if (k) åpne(prosjekt(k.dataset.id));
};
$("#liste").onkeydown = (e) => {
  if (e.key === "Enter" && e.target.matches(".prosjekt")) åpne(prosjekt(e.target.dataset.id));
};
$("#lukk").onclick = $("#avbryt").onclick = () => dialog.close();
dialog.addEventListener("close", () => (redigerer = null));
$("#dialog-klokke").onclick = () => {
  const id = redigerer;
  dialog.close();
  klokke?.prosjekt_id === id ? stoppKlokke() : startKlokkeFor(id);
};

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
  const blirFerdig = !ny && rad.status === "ferdig" && prosjekt(redigerer)?.status !== "ferdig";
  if (!(await lagreRad("prosjekter", rad, redigerer))) return;
  dialog.close();
  if (blirFerdig) { konfetti(); toast(`🎉 «${rad.navn}» er ferdig – godt jobba!`); }
  else toast(ny ? "Prosjekt opprettet 🎉" : "Lagret ✔");
  await last();
};

$("#slett").onclick = async () => {
  const p = prosjekt(redigerer);
  if (!p || !confirm(`Slette «${p.navn}»? Oppgavene slettes også. Du kan angre rett etterpå.`)) return;
  const oppg = D.oppgaver.filter((o) => o.prosjekt_id === p.id);
  const gjortRader = D.gjort.filter((g) => g.prosjekt_id === p.id);
  const koblet = Object.fromEntries(["kostnader", "domener", "timer"].map((tb) => [tb, D[tb].filter((x) => x.prosjekt_id === p.id).map((x) => x.id)]));
  if (!(await slettRad("prosjekter", p.id))) return;
  dialog.close();
  await last();
  toast(`«${p.navn}» slettet`, {
    handling: "Angre",
    gjør: async () => {
      const { error } = await sb.from("prosjekter").insert(p);
      if (error) return toast("Kunne ikke gjenopprette: " + error.message, true);
      if (oppg.length) await sb.from("oppgaver").insert(oppg);
      if (gjortRader.length) await sb.from("gjort").insert(gjortRader);
      for (const [tb, ids] of Object.entries(koblet)) if (ids.length) await sb.from(tb).update({ prosjekt_id: p.id }).in("id", ids);
      await last();
      toast("Gjenopprettet ↩");
    },
  });
};

// ---------- Oppgaver (felles) ----------
function oppgaveRad(o, medProsjekt) {
  const frist = !o.ferdig && fristInfo(o.frist);
  return `
    <li data-oppgave="${o.id}" class="oppgave ${o.ferdig ? "ferdig" : ""}">
      <label class="sjekk"><input type="checkbox" ${o.ferdig ? "checked" : ""}><span class="boks" aria-hidden="true"></span><span class="oppgave-tekst">${esc(o.tekst)}</span></label>
      <span class="rad-meta">
        ${medProsjekt && o.prosjekt_id ? prosjektPill(o.prosjekt_id) : ""}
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
  $("#oppgaver").innerHTML = mine.map((o) => oppgaveRad(o, false)).join("") ||
    `<li class="tom-rad">Ingen oppgaver ennå. De dukker også opp under To do og I dag.</li>`;
}

function tegnGjort() {
  const mine = D.gjort.filter((g) => g.prosjekt_id === redigerer)
    .sort((a, b) => b.dato.localeCompare(a.dato) || b.opprettet.localeCompare(a.opprettet));
  $("#gjort-liste").innerHTML = mine.map((g) => `
    <li data-gjort="${g.id}">
      <span class="gjort-rad"><span class="gjort-tekst">${esc(g.tekst)}</span></span>
      <span class="rad-meta"><span class="gjort-dag">${g.dato === iDag() ? "i dag" : langDato(g.dato)}</span>
        <button type="button" class="ikonknapp" data-slett-gjort aria-label="Slett">×</button></span>
    </li>`).join("") || `<li class="tom-rad">Ingenting logget ennå.</li>`;
}

async function leggTilGjort() {
  const inp = $("#ny-gjort");
  const tekst = inp.value.trim();
  if (!tekst || !redigerer) return;
  const dato = $("#ny-gjort-dato").value || iDag();
  const { data, error } = await sb.from("gjort").insert({ prosjekt_id: redigerer, tekst, dato }).select().single();
  if (error) return toast("Kunne ikke logge: " + error.message, true);
  D.gjort.push(data);
  inp.value = "";
  inp.focus();
  tegnAlt();
  toast("✅ Logget");
}
$("#legg-til-gjort").onclick = leggTilGjort;
$("#ny-gjort").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); leggTilGjort(); } };
$("#gjort-liste").onclick = async (e) => {
  const li = e.target.closest("li[data-gjort]");
  if (!li || !e.target.closest("[data-slett-gjort]")) return;
  const g = D.gjort.find((x) => x.id === li.dataset.gjort);
  if (g) await slettMedAngre("gjort", g, "Fjernet fra loggen");
};

// Avhuking av en oppgave på et prosjekt logger den som «gjort» (og fjerner den igjen ved angring)
async function loggOppgaveGjort(o, ferdig) {
  if (!o.prosjekt_id) return;
  if (ferdig) {
    if (D.gjort.some((g) => g.oppgave_id === o.id)) return;
    const { data } = await sb.from("gjort").insert({ prosjekt_id: o.prosjekt_id, oppgave_id: o.id, tekst: o.tekst, dato: iDag() }).select().single();
    if (data) D.gjort.push(data);
  } else {
    await sb.from("gjort").delete().eq("oppgave_id", o.id);
    D.gjort = D.gjort.filter((g) => g.oppgave_id !== o.id);
  }
}

async function leggTilOppgave(tekst, prosjekt_id, frist) {
  const { data, error } = await sb.from("oppgaver").insert({ tekst, prosjekt_id: prosjekt_id || null, frist: frist || null }).select().single();
  if (error) { toast("Kunne ikke legge til: " + error.message, true); return false; }
  D.oppgaver.push(data);
  tegnAlt();
  return true;
}

async function leggTilSmart(råtekst, standard = {}) {
  if (!råtekst.trim()) return false;
  const r = parseOppgave(råtekst);
  const ok = await leggTilOppgave(r.tekst, r.prosjekt_id || standard.prosjekt_id, r.frist || standard.frist);
  if (ok) {
    const p = prosjekt(r.prosjekt_id || standard.prosjekt_id);
    const f = r.frist || standard.frist;
    toast(`✅ Lagt til${p ? ` i ${p.navn}` : ""}${f ? ` · ${dagDato(f)}` : ""}`);
  }
  return ok;
}

async function leggTilFraDialog() {
  const inp = $("#ny-oppgave");
  if (!inp.value.trim() || !redigerer) return;
  if (await leggTilSmart(inp.value, { prosjekt_id: redigerer })) { inp.value = ""; inp.focus(); }
}
$("#legg-til-oppgave").onclick = leggTilFraDialog;
$("#ny-oppgave").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); leggTilFraDialog(); } };

async function oppgaveKlikk(e) {
  const li = e.target.closest("li[data-oppgave]");
  if (!li || e.target.closest("[data-apne]")) return;
  const o = D.oppgaver.find((x) => x.id === li.dataset.oppgave);
  if (!o) return;
  if (e.target.closest("[data-slett-oppgave]")) {
    await slettMedAngre("oppgaver", o, "Oppgave slettet");
  } else if (e.target.closest("[data-rediger]")) {
    redigerOppgave(o);
  } else if (e.target.matches("input[type=checkbox]")) {
    const ferdig = e.target.checked;
    li.classList.toggle("ferdig", ferdig);
    li.classList.add("animerer");
    const { error } = await sb.from("oppgaver").update({ ferdig }).eq("id", o.id);
    if (error) { e.target.checked = !ferdig; li.classList.toggle("ferdig", !ferdig); return toast(error.message, true); }
    o.ferdig = ferdig;
    await loggOppgaveGjort(o, ferdig);
    if (ferdig) {
      const igjen = D.oppgaver.filter((x) => !x.ferdig && x.frist && dagerTil(x.frist) <= 0).length;
      if (igjen === 0 && o.frist && dagerTil(o.frist) <= 0) { konfetti(); toast("🎉 Alt for i dag er gjort!"); }
      else { konfetti(35); toast("Bra jobba! ✨", { handling: "Angre", gjør: async () => { await sb.from("oppgaver").update({ ferdig: false }).eq("id", o.id); o.ferdig = false; await loggOppgaveGjort(o, false); tegnAlt(); } }); }
    }
    setTimeout(tegnAlt, 380);
  }
}
for (const id of ["#oppgaver", "#todo-grupper", "#hjem-oppgaver"]) $(id).addEventListener("click", oppgaveKlikk);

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
    slett: () => slettMedAngre("oppgaver", o, "Oppgave slettet"),
  });
}

// ---------- To do ----------
const oppdaterTodoHint = koblHint($("#todo-input"), $("#todo-hint"));
function tegnTodo() {
  const valgtNy = $("#todo-prosjekt").value;
  $("#todo-prosjekt").innerHTML = prosjektValg(valgtNy, "Generelt (uten prosjekt)");
  const valgtFilter = $("#todo-prosjektfilter").value;
  $("#todo-prosjektfilter").innerHTML = `<option value="*">Alle</option><option value="-">Generelt</option>` +
    prosjektValg("", "").replace('<option value=""></option>', "");
  $("#todo-prosjektfilter").value = valgtFilter || "*";
  if (!$("#todo-prosjektfilter").value) $("#todo-prosjektfilter").value = "*";

  const pf = $("#todo-prosjektfilter").value;
  const liste = D.oppgaver.filter((o) => {
    if (todoVis === "apne" && o.ferdig) return false;
    if (todoVis === "ferdige" && !o.ferdig) return false;
    if (pf === "-") return !o.prosjekt_id;
    if (pf !== "*") return o.prosjekt_id === pf;
    return true;
  });
  const grupper = oppgaveGrupper(liste, todoVis !== "apne");
  $("#todo-grupper").innerHTML = grupper.map(([tittel, klasse, l]) => `
    <section class="todo-gruppe">
      <h3 class="gruppe-tittel ${klasse}">${tittel} <span>${l.length}</span></h3>
      <ul class="card liste">${l.map((o) => oppgaveRad(o, pf === "*")).join("")}</ul>
    </section>`).join("") ||
    `<div class="tom"><span>${todoVis === "ferdige" ? "📭" : "🎉"}</span><p>${todoVis === "ferdige" ? "Ingen ferdige oppgaver ennå." : "Ingen åpne oppgaver – helt ajour!"}</p></div>`;
}
$("#todo-skjema").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  if (await leggTilSmart(f.tekst.value, { prosjekt_id: f.prosjekt_id.value, frist: f.frist.value })) {
    f.tekst.value = ""; f.frist.value = ""; f.tekst.focus(); oppdaterTodoHint();
  }
};
$("#todo-filter").onclick = (e) => {
  const b = e.target.closest("[data-vis]");
  if (!b) return;
  todoVis = b.dataset.vis;
  $$("#todo-filter button").forEach((c) => c.classList.toggle("valgt", c === b));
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
  const fordeling = (map, navnFn, fargeFn) => [...map].sort((a, b) => b[1] - a[1]).map(([k, v]) => `
    <li title="${kr(v)} per måned · ${Math.round((v / mnd) * 100)} %"><span class="fordeling-navn">${navnFn(k)}</span><span class="fordeling-bar"><span style="width:${mnd ? (v / mnd) * 100 : 0}%;${fargeFn ? `background:${fargeFn(k)}` : ""}"></span></span><b>${kr(v)}</b></li>`).join("")
    || `<li class="muted liten">Ingen faste kostnader ennå.</li>`;

  $("#kost-topp").innerHTML = `
    <div class="card total">
      <span class="muted">Totalt per måned</span>
      <b class="stor">${kr(mnd)}</b>
      <span class="muted">${kr(mnd * 12)} per år${engang ? ` · ${kr(engang)} i engangskostnader` : ""}</span>
      <span class="muted liten">≈ ${kr(mnd / 30)} per dag</span>
    </div>
    <div class="card fordeling"><h3>Per prosjekt</h3><ul>${fordeling(perProsjekt, (id) => id ? esc(prosjekt(id)?.navn || "Slettet prosjekt") : "Generelt", (id) => esc(prosjekt(id)?.farge || "#94a3b8"))}</ul></div>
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
    `<tbody><tr><td class="tom-rad">💸 Ingen kostnader ennå — trykk <b>+ Ny kostnad</b> for å legge inn abonnementer, API-er og hosting.</td></tr></tbody>`;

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
    slett: k && (() => slettMedAngre("kostnader", k, "Kostnad slettet")),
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
    `<tbody><tr><td class="tom-rad">🌐 Ingen domener ennå — legg dem inn, så får du varsel ${DOMENE_VARSEL_DAGER} dager før de går ut.</td></tr></tbody>`;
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
    slett: d && (() => slettMedAngre("domener", d, "Domene slettet")),
  });
}
$("#nytt-domene").onclick = () => redigerDomene();
$("#domene-tabell").onclick = (e) => {
  if (e.target.closest("a, [data-apne]")) return;
  const tr = e.target.closest("tr[data-domene]");
  if (tr) redigerDomene(D.domener.find((d) => d.id === tr.dataset.domene));
};

// ---------- Timer ----------
const HEAT_UKER = 26;
function nivå(v) { return !v ? 0 : v < 1 ? 1 : v < 2 ? 2 : v < 4 ? 3 : v < 6 ? 4 : 5; }

function tegnHeatmap() {
  const perDag = new Map();
  for (const x of D.timer) perDag.set(x.dato, (perDag.get(x.dato) || 0) + Number(x.timer));
  const start = ukeStart(-(HEAT_UKER - 1)), idag = iDag();
  let celler = "", måneder = "", sum = 0, beste = null, forrigeMnd = -1;
  for (let u = 0; u < HEAT_UKER; u++) {
    const uStart = new Date(start); uStart.setDate(start.getDate() + u * 7);
    const mnd = uStart.getMonth();
    måneder += `<span style="grid-column:${u + 1}">${mnd !== forrigeMnd ? uStart.toLocaleDateString("nb-NO", { month: "short" }) : ""}</span>`;
    forrigeMnd = mnd;
    for (let d = 0; d < 7; d++) {
      const dato = new Date(uStart); dato.setDate(uStart.getDate() + d);
      const iso = isoDato(dato);
      if (iso > idag) { celler += `<span class="celle fremtid" style="grid-column:${u + 1};grid-row:${d + 1}"></span>`; continue; }
      const v = perDag.get(iso) || 0;
      sum += v;
      if (v && (!beste || v > beste[1])) beste = [iso, v];
      celler += `<span class="celle n${nivå(v)} ${iso === idag ? "idag" : ""}" style="grid-column:${u + 1};grid-row:${d + 1}" data-tip="${dagDato(iso)}: ${v ? t(v) : "ingen timer"}"></span>`;
    }
  }
  const s = streak();
  $("#heatmap-panel").innerHTML = `
    <div class="panel-hode">
      <h2>Aktivitet siste ${HEAT_UKER} uker</h2>
      <div class="heat-stats"><span><b>${t(sum)}</b> totalt</span>${beste ? `<span>Beste dag: <b>${kortDato(beste[0])}</b> (${t(beste[1])})</span>` : ""}<span>🔥 <b>${s}</b> ${s === 1 ? "dag" : "dager"} på rad</span></div>
    </div>
    <div class="heatmap-wrap">
      <div class="heatmap" style="--uker:${HEAT_UKER}" role="img" aria-label="Timer per dag de siste ${HEAT_UKER} ukene. Totalt ${t(sum)}.">
        <div class="heat-dager"><span style="grid-row:1">Man</span><span style="grid-row:3">Ons</span><span style="grid-row:5">Fre</span></div>
        <div class="heat-mnd">${måneder}</div>
        <div class="heat-grid">${celler}</div>
      </div>
    </div>
    <div class="heat-legende"><span class="muted liten">Mindre</span>${[0, 1, 2, 3, 4, 5].map((n, i) =>
      `<span class="celle n${n}" data-tip="${["Ingen timer", "Under 1 t", "1–2 t", "2–4 t", "4–6 t", "6 t eller mer"][i]}"></span>`).join("")}<span class="muted liten">Mer</span></div>`;
}

function tegnTimer() {
  const valgt = $("#timer-prosjekt").value || hent("sisteProsjekt", "");
  $("#timer-prosjekt").innerHTML = prosjektValg(valgt, "Uten prosjekt");
  tegnHeatmap();

  const dager = ukeDager(ukeOffset);
  $("#uke-tittel").textContent = `Uke ${ukenummer(dager[0])} · ${kortDato(dager[0])} – ${kortDato(dager[6])}`;
  $("#uke-idag").hidden = ukeOffset === 0;

  const iUka = D.timer.filter((x) => dager.includes(x.dato));
  const total = iUka.reduce((s, x) => s + Number(x.timer), 0);
  const forrige = timerIUke(ukeOffset - 1);
  const mndStart = iDag().slice(0, 7);
  const denneMnd = D.timer.filter((x) => x.dato.startsWith(mndStart)).reduce((s, x) => s + Number(x.timer), 0);
  const diff = total - forrige;
  const andel = Math.min(1, total / (ukemaal || 1));
  $("#timer-stats").innerHTML = `
    <div class="stat card maal-stat"><span class="stat-ikon">🎯</span><div class="maal-innhold"><span><b>${t(total)}</b> <span class="muted">av ${t(ukemaal)}</span></span>
      <div class="maaler liten ${andel >= 1 ? "nådd" : ""}"><span style="width:${andel * 100}%"></span></div></div></div>
    <div class="stat card"><span class="stat-ikon">${diff >= 0 ? "📈" : "📉"}</span><b>${(diff >= 0 ? "+" : "−") + t(Math.abs(diff))}</b><span>mot uka før</span></div>
    <div class="stat card"><span class="stat-ikon">🗓️</span><b>${t(denneMnd)}</b><span>denne måneden</span></div>`;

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
      <span><b>${t(x.timer)}</b> <span class="muted">${dagDato(x.dato)}</span>${x.notat ? ` – ${esc(x.notat)}` : ""}</span>
      <span class="rad-meta">${prosjektPill(x.prosjekt_id)}
        <button type="button" class="ikonknapp" data-rediger aria-label="Rediger">✎</button>
        <button type="button" class="ikonknapp" data-slett-timer aria-label="Slett">×</button>
      </span>
    </li>`).join("") || `<li class="tom-rad">Ingen registreringer denne uka.</li>`;
}

async function loggTimer(rad) {
  const før = timerIUke(0);
  if (!(await lagreRad("timer", rad))) return false;
  if (rad.prosjekt_id) husk("sisteProsjekt", rad.prosjekt_id);
  await last();
  const etter = timerIUke(0);
  if (før < ukemaal && etter >= ukemaal) { konfetti(); toast(`🎯 Ukemålet på ${t(ukemaal)} er nådd – sterkt!`); }
  else toast(`${t(rad.timer)} logget 💪`);
  return true;
}

$("#timer-skjema").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  const rad = { prosjekt_id: f.prosjekt_id.value || null, timer: Number(f.timer.value), dato: f.dato.value, notat: f.notat.value.trim() };
  if (await loggTimer(rad)) { f.timer.value = ""; f.notat.value = ""; }
};
$("#timer-hurtigvalg").onclick = (e) => {
  const b = e.target.closest("[data-timer]");
  if (!b) return;
  $("#timer-skjema").timer.value = b.dataset.timer;
  $("#timer-skjema").notat.focus();
};
$("#uke-forrige").onclick = () => { ukeOffset--; tegnTimer(); };
$("#uke-neste").onclick = () => { ukeOffset++; tegnTimer(); };
$("#uke-idag").onclick = () => { ukeOffset = 0; tegnTimer(); };
$("#timer-liste").onclick = async (e) => {
  const li = e.target.closest("li[data-timer]");
  if (!li || e.target.closest("[data-apne]")) return;
  const x = D.timer.find((y) => y.id === li.dataset.timer);
  if (e.target.closest("[data-slett-timer]")) {
    await slettMedAngre("timer", x, `${t(x.timer)} slettet`);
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
      slett: () => slettMedAngre("timer", x, `${t(x.timer)} slettet`),
    });
  }
};

// Tooltip for heatmap
const tip = $("#tooltip");
document.addEventListener("mouseover", (e) => {
  const el = e.target.closest("[data-tip]");
  if (!el) { tip.hidden = true; return; }
  tip.textContent = el.dataset.tip;
  tip.hidden = false;
  const r = el.getBoundingClientRect();
  tip.style.left = `${Math.min(innerWidth - tip.offsetWidth - 8, Math.max(8, r.left + r.width / 2 - tip.offsetWidth / 2))}px`;
  tip.style.top = `${r.top - tip.offsetHeight - 8}px`;
});

// ---------- Stoppeklokke ----------
function oppdaterKlokke() {
  const el = $("#klokke");
  if (!klokke) {
    el.classList.remove("går");
    el.querySelector(".klokke-ikon").textContent = "▶";
    el.querySelector(".klokke-tekst").textContent = "Start klokke";
    document.title = "Prosjekter";
    return;
  }
  const ms = Date.now() - klokke.start;
  const p = prosjekt(klokke.prosjekt_id);
  el.classList.add("går");
  el.style.setProperty("--farge", p?.farge || "#6366f1");
  el.querySelector(".klokke-ikon").textContent = "■";
  el.querySelector(".klokke-tekst").textContent = `${varighet(ms)}${p ? " · " + p.navn : ""}`;
  document.title = `⏱ ${varighet(ms)} · Prosjekter`;
}
setInterval(() => { if (klokke) oppdaterKlokke(); }, 1000);

function startKlokkeFor(prosjekt_id) {
  if (klokke) {
    return toast("Klokka går allerede", { handling: "Stopp den", gjør: stoppKlokke });
  }
  klokke = { start: Date.now(), prosjekt_id: prosjekt_id || null };
  husk("klokke", klokke);
  const p = prosjekt(prosjekt_id);
  toast(`⏱ Klokka går${p ? " for " + p.navn : ""} – trykk på den øverst for å stoppe`);
  tegnAlt();
}

function velgOgStartKlokke() {
  åpneSkjema({
    tittel: "▶ Start stoppeklokke",
    felter: [{ navn: "prosjekt_id", label: "Hva skal du jobbe med?", type: "prosjekt", full: true }],
    verdier: { prosjekt_id: hent("sisteProsjekt", null) },
    lagreTekst: "▶ Start",
    toastTekst: null,
    lastPåNytt: false,
    lagre: (rad) => { startKlokkeFor(rad.prosjekt_id); return true; },
  });
}

function stoppKlokke() {
  if (!klokke) return;
  const ms = Date.now() - klokke.start;
  const timer = Math.min(24, Math.max(0.25, Math.round(ms / 9e5) / 4));
  åpneSkjema({
    tittel: `⏹ Du jobbet ${varighet(ms)}`,
    felter: [
      { navn: "prosjekt_id", label: "Prosjekt", type: "prosjekt" },
      { navn: "timer", label: "Timer (avrundet til ¼)", type: "number", step: "0.25", påkrevd: true },
      { navn: "dato", label: "Dato", type: "date", påkrevd: true },
      { navn: "notat", label: "Hva gjorde du?", full: true, placeholder: "Valgfritt" },
    ],
    verdier: { prosjekt_id: klokke.prosjekt_id, timer, dato: isoDato(new Date(klokke.start)), notat: "" },
    lagreTekst: "Logg tid",
    toastTekst: null,
    lastPåNytt: false,
    lagre: async (rad) => {
      if (!(await loggTimer(rad))) return false;
      klokke = null; husk("klokke", null); oppdaterKlokke(); tegnAlt();
      return true;
    },
    slettTekst: "Forkast",
    slett: async () => {
      if (!confirm("Forkaste tiden uten å logge den?")) return false;
      klokke = null; husk("klokke", null); tegnAlt(); toast("Klokka er nullstilt");
      return true;
    },
  });
}
const klokkeKlikk = () => (klokke ? stoppKlokke() : velgOgStartKlokke());
$("#klokke").onclick = klokkeKlikk;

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

function åpneSkjema({ tittel, felter, verdier = {}, lagre, slett, lagreTekst = "Lagre", slettTekst = "Slett", toastTekst = "Lagret ✔", lastPåNytt = true }) {
  gen.innerHTML = `
    <div class="dialog-hode"><h2>${esc(tittel)}</h2><button type="button" class="lukk" data-lukk aria-label="Lukk">×</button></div>
    <div class="skjema-grid">${felter.map((f) => feltHtml(f, verdier)).join("")}</div>
    <div class="dialog-fot">
      ${slett ? `<button type="button" class="btn fare" data-slett>${esc(slettTekst)}</button>` : ""}
      <span class="spacer"></span>
      <button type="button" class="btn ghost" data-lukk>Avbryt</button>
      <button class="btn primary">${esc(lagreTekst)}</button>
    </div>`;
  gen.querySelectorAll("[data-lukk]").forEach((b) => (b.onclick = () => genDialog.close()));
  if (slett) gen.querySelector("[data-slett]").onclick = async () => {
    if (await slett()) genDialog.close();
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
    const knapp = gen.querySelector(".btn.primary");
    knapp.disabled = true;
    const ok = await lagre(rad);
    knapp.disabled = false;
    if (!ok) return;
    genDialog.close();
    if (toastTekst) toast(toastTekst);
    if (lastPåNytt) await last();
  };
  genDialog.showModal();
  gen.querySelector("input:not([type=checkbox]), select, textarea")?.focus();
}

// ---------- Kommandopalett (Ctrl/⌘ K) ----------
const palett = $("#palett"), palettInput = $("#palett-input");
let palettTreff = [], palettIndeks = 0;

function palettKandidater() {
  const k = [
    { ikon: "➕", tittel: "Nytt prosjekt", type: "Handling", kjør: () => åpne() },
    { ikon: "✅", tittel: "Ny oppgave", type: "Handling", kjør: () => { velgFane("todo"); $("#todo-input").focus(); } },
    { ikon: klokke ? "⏹" : "▶", tittel: klokke ? "Stopp stoppeklokka" : "Start stoppeklokke", type: "Handling", kjør: klokkeKlikk },
    { ikon: "⏱️", tittel: "Logg tid", type: "Handling", kjør: () => { velgFane("timer"); $("#timer-skjema").timer.focus(); } },
    { ikon: "💰", tittel: "Ny kostnad", type: "Handling", kjør: () => redigerKostnad() },
    { ikon: "🌐", tittel: "Nytt domene", type: "Handling", kjør: () => redigerDomene() },
    { ikon: "🌓", tittel: "Bytt tema (lys/mørk)", type: "Handling", kjør: () => {
      const mørkNå = gjeldendeTema() === "mork" || (gjeldendeTema() === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
      settTema(mørkNå ? "lys" : "mork");
    } },
    { ikon: "▥", tittel: "Vis prosjekter som tavle", type: "Handling", kjør: () => { prosjektVisning = "tavle"; husk("visning", "tavle"); velgFane("prosjekter"); tegnProsjekter(); } },
    { ikon: "💾", tittel: "Last ned sikkerhetskopi", type: "Handling", kjør: eksporter },
    { ikon: "⌨️", tittel: "Hurtigtaster", type: "Handling", kjør: () => $("#hjelp").showModal() },
    ...Object.entries(FANER).map(([id, f]) => ({ ikon: f.ikon, tittel: `Gå til ${f.navn}`, type: "Fane", kjør: () => velgFane(id) })),
    ...D.prosjekter.map((p) => ({ ikonHtml: `<span class="prikk" style="--farge:${esc(p.farge)}"></span>`, tittel: p.navn,
      under: p.neste_steg || p.beskrivelse, type: STATUS[p.status].navn, prosjekt: true, kjør: () => åpne(p) })),
    ...D.oppgaver.filter((o) => !o.ferdig).map((o) => ({ ikon: "○", tittel: o.tekst,
      under: [prosjekt(o.prosjekt_id)?.navn, o.frist && dagDato(o.frist)].filter(Boolean).join(" · "), type: "Oppgave", kjør: () => redigerOppgave(o) })),
    ...D.domener.map((d) => ({ ikon: "🌐", tittel: d.domene, under: d.utloper ? `Utløper ${langDato(d.utloper)}` : "", type: "Domene", kjør: () => redigerDomene(d) })),
    ...D.kostnader.map((x) => ({ ikon: "💳", tittel: x.navn, under: `${belopF(x.belop, x.valuta)} ${INTERVALL[x.intervall]}`, type: "Kostnad", kjør: () => redigerKostnad(x) })),
  ];
  return k;
}

function tegnPalett() {
  const q = palettInput.value.trim();
  const ord = norm(q).split(" ").filter(Boolean);
  let liste = palettKandidater();
  if (!ord.length) {
    liste = [...liste.filter((x) => x.type === "Handling").slice(0, 6),
      ...liste.filter((x) => x.prosjekt && x.type === "Aktiv").slice(0, 6)];
  } else {
    liste = liste.map((x, i) => {
      const tittel = norm(x.tittel), alt = tittel + " " + norm(x.under) + " " + norm(x.type);
      if (!ord.every((o) => alt.includes(o))) return null;
      return { ...x, score: (tittel.startsWith(ord[0]) ? 0 : tittel.includes(ord[0]) ? 1 : 2) * 1000 + i };
    }).filter(Boolean).sort((a, b) => a.score - b.score).slice(0, 40);
    const r = parseOppgave(q);
    const p = prosjekt(r.prosjekt_id);
    liste.push({ ikon: "✨", tittel: `Lag oppgave: «${r.tekst}»`, under: [p?.navn, r.frist && dagDato(r.frist)].filter(Boolean).join(" · "), type: "Ny",
      kjør: () => leggTilSmart(q) });
  }
  palettTreff = liste;
  palettIndeks = Math.min(palettIndeks, Math.max(0, liste.length - 1));
  if (ord.length && liste.length > 1 && liste[0].type === "Ny") palettIndeks = 0;
  $("#palett-liste").innerHTML = liste.map((x, i) => `
    <li role="option" data-i="${i}" class="${i === palettIndeks ? "aktiv" : ""}" aria-selected="${i === palettIndeks}">
      <span class="palett-ikon">${x.ikonHtml || esc(x.ikon)}</span>
      <span class="palett-tekst"><b>${esc(x.tittel)}</b>${x.under ? `<span class="muted">${esc(x.under)}</span>` : ""}</span>
      <span class="palett-type">${esc(x.type)}</span>
    </li>`).join("");
  $("#palett-liste .aktiv")?.scrollIntoView({ block: "nearest" });
}

function åpnePalett() {
  $("#meny").hidden = true;
  palettInput.value = "";
  palettIndeks = 0;
  tegnPalett();
  palett.showModal();
  palettInput.focus();
}
function kjørPalett(i) {
  const x = palettTreff[i];
  if (!x) return;
  palett.close();
  x.kjør();
}
palettInput.addEventListener("input", () => { palettIndeks = 0; tegnPalett(); });
palettInput.addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown") { e.preventDefault(); palettIndeks = Math.min(palettTreff.length - 1, palettIndeks + 1); tegnPalett(); }
  else if (e.key === "ArrowUp") { e.preventDefault(); palettIndeks = Math.max(0, palettIndeks - 1); tegnPalett(); }
  else if (e.key === "Enter") { e.preventDefault(); kjørPalett(palettIndeks); }
});
$("#palett-liste").addEventListener("click", (e) => { const li = e.target.closest("[data-i]"); if (li) kjørPalett(+li.dataset.i); });
$("#palett-liste").addEventListener("mousemove", (e) => {
  const li = e.target.closest("[data-i]");
  if (li && +li.dataset.i !== palettIndeks) { palettIndeks = +li.dataset.i; $$("#palett-liste li").forEach((x) => x.classList.toggle("aktiv", x === li)); }
});
palett.addEventListener("click", (e) => { if (e.target === palett) palett.close(); });
$("#apne-palett").onclick = åpnePalett;

// ---------- Meny, hjelp, eksport ----------
$("#meny-knapp").onclick = (e) => { e.stopPropagation(); $("#meny").hidden = !$("#meny").hidden; };
$("#ukemaal").onchange = (e) => {
  ukemaal = Math.max(1, Number(e.target.value) || 10);
  husk("ukemaal", ukemaal);
  tegnAlt();
  toast(`🎯 Ukemål satt til ${t(ukemaal)}`);
};
$("#vis-hjelp").onclick = () => { $("#meny").hidden = true; $("#hjelp").showModal(); };
$("[data-lukk-hjelp]").onclick = () => $("#hjelp").close();
for (const d of ["#hjelp", "#dialog", "#gen-dialog"]) $(d).addEventListener("click", (e) => { if (e.target === $(d)) $(d).close(); });

function eksporter() {
  const data = { eksportert: new Date().toISOString(), ...D };
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: `prosjekter-backup-${iDag()}.json` });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast("💾 Sikkerhetskopi lastet ned");
}
$("#eksporter").onclick = () => { $("#meny").hidden = true; eksporter(); };

// ---------- Hurtigtaster ----------
function nyTing() {
  ({
    hjem: () => $("#hjem-input").focus(),
    prosjekter: () => åpne(),
    todo: () => $("#todo-input").focus(),
    kostnader: () => redigerKostnad(),
    domener: () => redigerDomene(),
    timer: () => $("#timer-skjema").timer.focus(),
  })[fane]();
}
document.addEventListener("keydown", (e) => {
  if ($("#app").hidden) return;
  if (e.key === "Escape" && !$("#meny").hidden) { $("#meny").hidden = true; return; }
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    return palett.open ? palett.close() : åpnePalett();
  }
  if (document.querySelector("dialog[open]") || e.metaKey || e.ctrlKey || e.altKey) return;
  if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
    if (e.key === "Escape") document.activeElement.blur();
    return;
  }
  const tast = e.key;
  const faneliste = Object.keys(FANER);
  if (tast === "/") { velgFane("prosjekter"); $("#sok").focus(); }
  else if (tast === "n" || tast === "N") nyTing();
  else if (tast === "t" || tast === "T") klokkeKlikk();
  else if (tast === "?") $("#hjelp").showModal();
  else if (/^[1-6]$/.test(tast)) velgFane(faneliste[+tast - 1]);
  else return;
  e.preventDefault();
});
