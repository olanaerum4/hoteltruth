// Betalingssiden: Stripes innebygde betalingsskjema (Checkout, ui_mode "form").
// Serveren lager Checkout-økten og gir oss bare client_secret; kortdata går rett til Stripe.
import { initAnalytics, track } from "/analytics.js";

const $ = (sel) => document.querySelector(sel);

const PRODUCTS = {
  pro: { path: "/api/billing/checkout", body: { plan: "pro" } },
  studio: { path: "/api/billing/checkout", body: { plan: "studio" } },
  topup: { path: "/api/billing/topup", body: undefined },
};

// Skjemaet i Snipt sine farger: mørk knapp, runde hjørner, samme blekk som resten av siden.
// Flaten rundt er alltid hvit (også i mørk modus), så skjemaet passer inn.
const SYSTEM_FONT =
  'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';
const APPEARANCE = {
  theme: "stripe",
  labels: "auto",
  inputs: "spaced",
  variables: {
    borderRadius: "12px",
    colorBackground: "#ffffff",
    colorDanger: "#d92d20",
    colorPrimary: "#1d1534",
    colorSuccess: "#2f6b00",
    colorText: "#1d1534",
    colorTextSecondary: "#5d5272",
    fontFamily: SYSTEM_FONT,
    fontSizeBase: "16px",
    spacingUnit: "4px",
  },
  rules: {
    ".Input": { border: "1.5px solid rgba(29, 21, 52, 0.22)", boxShadow: "none" },
    ".Input:focus": { border: "1.5px solid #1d1534", boxShadow: "0 0 0 3px #7fd3ff" },
    ".Tab": { border: "1.5px solid rgba(29, 21, 52, 0.22)", boxShadow: "none" },
    ".Tab--selected": { border: "1.5px solid #1d1534", boxShadow: "0 0 0 1px #1d1534" },
  },
};

function features(cfg, plan) {
  const list = [
    `${plan.monthly_minutes} minutes of video every month`,
    `Videos up to ${plan.max_video_minutes} minutes long`,
    "Captions, emojis, colors and B-roll",
    "Full clip editor",
  ];
  if (cfg.watermark_free_plan) list.push("No watermark on your clips");
  if (plan.visual_mode) list.push("Visual mode for gaming and vlogs");
  if (plan.priority_queue) list.push("Priority queue");
  if (plan.max_active_jobs > 1) list.push(`${plan.max_active_jobs} videos at the same time`);
  return list;
}

function renderOrder(cfg, what) {
  const price = $("#order-price");
  const list = $("#order-features");
  let items = [];
  if (what === "topup") {
    const t = cfg.topup;
    $("#checkout-title").textContent = t ? `${t.minutes} extra minutes` : "Extra minutes";
    price.textContent = t ? `${t.price_label} · one-time` : "";
    items = ["Added to this month's minutes right away", "Valid until the end of the month"];
    $("#order-terms").textContent = "One-time payment. No subscription.";
  } else {
    const plan = (cfg.plans || []).find((p) => p.name === what);
    $("#checkout-title").textContent = plan ? `Snipt ${plan.label}` : "Snipt";
    if (plan) {
      if (plan.regular_price_label) {
        const was = document.createElement("s");
        was.className = "was";
        was.textContent = plan.regular_price_label.replace(/\s*\/.*$/, "");
        price.append(was, " ", plan.price_label);
        const offer = document.createElement("span");
        offer.className = "offer";
        offer.textContent = "Launch offer";
        price.append(" ", offer);
      } else {
        price.textContent = plan.price_label;
      }
      items = features(cfg, plan);
    }
    $("#order-terms").textContent =
      "Billed monthly. Cancel anytime under \"Manage billing\" – you keep your plan until the end of the period.";
  }
  for (const text of items) {
    const li = document.createElement("li");
    li.textContent = text;
    list.append(li);
  }
  document.title = `${$("#checkout-title").textContent} – Checkout – Snipt`;
}

function showError(text) {
  $("#checkout-loading").hidden = true;
  const box = $("#checkout-error");
  box.textContent = text;
  box.hidden = false;
  box.focus();
}

async function request(path, options = {}) {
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

async function main() {
  const what = new URLSearchParams(location.search).get("buy") || "pro";
  const product = PRODUCTS[what];
  if (!product) return showError("Unknown product. Go back to your account and try again.");
  const cfg = await request("/api/config").catch(() => null);
  if (cfg) {
    renderOrder(cfg, what);
    initAnalytics(cfg);
    track("Checkout opened", { product: what });
  }
  if (!cfg?.billing || !cfg.stripe_publishable) {
    return showError("Payments are not available right now. Please try again later.");
  }
  if (typeof window.Stripe !== "function") {
    return showError("Couldn't load the payment form. Check your connection or ad blocker and reload.");
  }

  const clientSecret = request(product.path, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: product.body ? JSON.stringify(product.body) : undefined,
  }).then((json) => json.client_secret);
  // Ikke innlogget: tilbake til innlogging, og hit igjen etterpå.
  clientSecret.catch((ex) => {
    if (ex.status === 401) {
      location.replace("/login.html?next=" + encodeURIComponent(location.pathname + location.search));
    } else {
      showError(ex.message);
    }
  });

  const stripe = window.Stripe(cfg.stripe_publishable);
  const checkout = stripe.initCheckoutFormSdk({ clientSecret, appearance: APPEARANCE });
  const form = checkout.createForm({ layout: "expanded" });
  form.mount("#checkout-form");

  const loaded = await checkout.loadActions();
  $("#checkout-loading").hidden = true;
  if (loaded.type !== "success") {
    return showError("Couldn't start the payment. Please try again.");
  }
  form.on("confirm", async (event) => {
    $("#checkout-error").hidden = true;
    try {
      // Stripe sender kunden til return_url (kontosiden) når betalingen er ferdig.
      await loaded.actions.confirm({ formConfirmEvent: event });
    } catch (error) {
      console.error("Payment confirmation error:", error);
      showError("The payment didn't go through. Check your details and try again.");
    }
  });
}

main().catch((ex) => showError(ex?.message || "Something went wrong."));
