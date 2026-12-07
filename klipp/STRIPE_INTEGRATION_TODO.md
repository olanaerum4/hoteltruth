# Stripe-integrasjon: gjenstående steg

Snipt bruker Stripes **innebygde betalingsskjema** (Checkout, `ui_mode: "form"`) på
`/checkout.html`. Serveren lager Checkout-økten, og nettleseren får bare `client_secret`.
Kortdata går rett til Stripe, aldri via Snipt.

## Values to Replace

Ingen plassholdere står igjen i koden. Pris-ID-ene og nøklene leses fra miljøvariabler,
og `mode` og `return_url` har ekte verdier.

**Files containing placeholders:** ingen.

| Field | Current Value | What to Set |
|-------|--------------|-------------|
| mode | `subscription` (Pro/Studio), `payment` (ekstraminutter) | Allerede riktig per produkt. |
| return_url | `<PUBLIC_BASE_URL>/account.html?upgraded=1&session_id={CHECKOUT_SESSION_ID}` og `…?topup=1&session_id={CHECKOUT_SESSION_ID}` | Allerede satt (kontosiden). |
| line_items[].price | `STRIPE_PRICE_PRO`, `STRIPE_PRICE_STUDIO`, `STRIPE_PRICE_TOPUP` | Pris-ID-ene (`price_…`) fra https://dashboard.stripe.com/prices, lagt inn på Railway. |

## Configured Parameters

Valgt i Checkout Studio og satt i koden. Endre dem bare her hvis du endrer dem i Studio.

**Files containing these parameters:**
- [core/billing.py](core/billing.py) (Checkout-økten)
- [web/checkout.js](web/checkout.js) (utseendet på skjemaet)

| Parameter | Value |
|-----------|-------|
| ui_mode | `form` |
| billing_address_collection | `auto` |
| phone_number_collection | `{ enabled: false }` |
| automatic_tax | `{ enabled: false }` |
| payment_method_collection | `always` (bare abonnement) |
| submit_type | `auto` |
| name_collection | `{ individual: { enabled: true, optional: true } }` |
| saved_payment_method_options | `{ payment_method_save: "enabled" }` |
| integration_identifier | `custom_embedded_web_0002` |
| appearance | `theme: stripe`, `labels: auto`, `inputs: spaced`, `colorPrimary: #0570de` … |

API-versjon: `2026-03-25.dahlia` (sendes som `Stripe-Version` på alle kall, se `API_VERSION` i
[core/billing.py](core/billing.py)).

## Oppsett

Miljøvariabler på Railway (verdier fra https://dashboard.stripe.com/test/apikeys):

| Variabel | Verdi |
|----------|-------|
| `STRIPE_SECRET_KEY` | `sk_test_…` (senere `sk_live_…`) |
| `STRIPE_PUBLISHABLE_KEY` | `pk_test_…` (senere `pk_live_…`) – **ny, påkrevd for skjemaet** |
| `STRIPE_WEBHOOK_SECRET` | `whsec_…` fra webhooken under |
| `STRIPE_PRICE_PRO` | `price_…` |
| `STRIPE_PRICE_STUDIO` | `price_…` |
| `STRIPE_PRICE_TOPUP` | `price_…` (valgfri) |

Betalingen slås på først når nøkkel, publiserbar nøkkel, webhook-secret og Pro-pris er satt.

**Webhook** (https://dashboard.stripe.com/workbench/webhooks):
URL `https://www.sniptclips.com/api/billing/webhook`, hendelser
`checkout.session.completed`, `customer.subscription.created`,
`customer.subscription.updated`, `customer.subscription.deleted`.

**Kundeportal:** Settings → Billing → Customer portal → aktiver, med plan-bytte mellom Pro og Studio.

Ingen nye avhengigheter: Snipt kaller Stripe-API-et direkte med `httpx`, og Stripe.js lastes fra
`https://js.stripe.com/dahlia/stripe.js` (aldri fra egen server, PCI-krav).

## Nye og endrede filer

- [web/checkout.html](web/checkout.html) – betalingssiden, laster Stripe.js
- [web/checkout.js](web/checkout.js) – henter `client_secret` og monterer skjemaet
- [core/billing.py](core/billing.py) – Checkout-økten (`ui_mode: form`, `return_url`)
- [api/auth.py](api/auth.py) – `/api/billing/checkout` og `/api/billing/topup` gir `{client_secret}`
- [api/security.py](api/security.py) – egen CSP for `/checkout.html` som tillater Stripe
- [api/routes.py](api/routes.py) – `/api/config` gir den publiserbare nøkkelen

## Slik virker det

1. Kunden trykker «Go Pro», «Go Studio» eller «+100 minutes» på kontosiden og havner på
   `/checkout.html?buy=pro|studio|topup`.
2. Siden spør serveren om en Checkout-økt og får `client_secret`.
3. Stripe.js viser skjemaet. Kunden betaler, og Stripe sender kunden til `return_url`
   (kontosiden).
4. Stripe sender `checkout.session.completed` til webhooken, som gir planen eller
   ekstraminuttene. Senere endringer (bytte, oppsigelse, feilet betaling) kommer som
   `customer.subscription.*`.

## Testing

Bruk testmodus og disse kortene, med hvilken som helst fremtidig dato og CVC:

| Kort | Resultat |
|------|----------|
| `4242 4242 4242 4242` | Betaling godkjent |
| `4000 0025 0000 3155` | Krever 3D Secure |
| `4000 0000 0000 9995` | Avvist (ikke nok dekning) |

Lokalt kan webhooks testes med `stripe listen --forward-to localhost:8000/api/billing/webhook`.

## Neste steg

- Ta et testkjøp av Pro, Studio og ekstraminutter, og sjekk at kontosiden viser riktig plan.
- Gå live: gjenta produkter, webhook og portal i live-modus, og bytt til `sk_live_…`,
  `pk_live_…`, ny `whsec_…` og nye `price_…`.
- Moms: når Stripe Tax er satt opp, slå på automatisk moms i Checkout Studio og oppdater
  `automatic_tax` i [core/billing.py](core/billing.py).

## Ressurser

- https://support.stripe.com
- https://docs.stripe.com/mcp
