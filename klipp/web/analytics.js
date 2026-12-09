// Analyse uten cookies (Plausible eller Umami), bare når serveren har slått det på.
// Ingen personopplysninger sendes: bare sidevisninger og navngitte hendelser.
const queue = [];
let provider = null;

function flush() {
  while (queue.length) send(...queue.shift());
}

function send(name, props) {
  if (provider === "plausible" && typeof window.plausible === "function") {
    window.plausible(name, props ? { props } : undefined);
  } else if (provider === "umami" && window.umami?.track) {
    window.umami.track(name, props);
  } else {
    queue.push([name, props]);
  }
}

/** Starter analysen ut fra /api/config (cfg.analytics). Trygt å kalle flere ganger. */
export function initAnalytics(cfg) {
  const a = cfg?.analytics;
  if (!a || provider || !a.src?.startsWith("https://")) return;
  provider = a.provider;
  const s = document.createElement("script");
  s.defer = true;
  s.src = a.src;
  if (a.provider === "plausible") s.dataset.domain = a.site;
  if (a.provider === "umami") s.dataset.websiteId = a.site;
  s.addEventListener("load", flush);
  document.head.append(s);
}

/** Registrerer en hendelse, f.eks. track("Signup"). Gjør ingenting når analysen er av. */
export function track(name, props) {
  if (provider) send(name, props);
  else if (queue.length < 20) queue.push([name, props]);
}
