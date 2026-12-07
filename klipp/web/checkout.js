// Betalingssiden: Stripes innebygde betalingsskjema (Checkout, ui_mode "form").
// Serveren lager Checkout-økten og gir oss bare client_secret; kortdata går rett til Stripe.
const $ = (sel) => document.querySelector(sel);

const PRODUCTS = {
  pro: { path: "/api/billing/checkout", body: { plan: "pro" }, title: "Snipt Pro" },
  studio: { path: "/api/billing/checkout", body: { plan: "studio" }, title: "Snipt Studio" },
  topup: { path: "/api/billing/topup", body: undefined, title: "Extra minutes" },
};

// Utseende valgt i Checkout Studio.
const APPEARANCE = {
  theme: "stripe",
  labels: "auto",
  inputs: "spaced",
  variables: {
    borderRadius: "4px",
    colorBackground: "#ffffff",
    colorDanger: "#df1b41",
    colorPrimary: "#0570de",
    colorSuccess: "#00c853",
    colorText: "#30313d",
    fontFamily: "default",
    fontSizeBase: "16px",
    spacingUnit: "4px",
  },
};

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
  $("#checkout-title").textContent = product.title;

  const cfg = await request("/api/config").catch(() => null);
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
