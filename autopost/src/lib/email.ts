import { appUrl } from "@/lib/media-url";

/**
 * Transactional email via Resend (https://resend.com). Without RESEND_API_KEY the
 * message is printed to the server log instead – handy locally, never silent in prod.
 */
export async function sendEmail(msg: { to: string; subject: string; text: string; html: string }) {
  const key = process.env.RESEND_API_KEY;
  const from = process.env.EMAIL_FROM || "Postkite <hello@postkite.net>";
  if (!key) {
    console.warn(`[email] RESEND_API_KEY not set – would send to ${msg.to}: ${msg.subject}\n${msg.text}`);
    return { ok: false as const, skipped: true };
  }
  const res = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: JSON.stringify({ from, to: [msg.to], subject: msg.subject, text: msg.text, html: msg.html }),
  });
  if (!res.ok) {
    console.error(`[email] Resend ${res.status}: ${await res.text().catch(() => "")}`);
    return { ok: false as const, skipped: false };
  }
  return { ok: true as const, skipped: false };
}

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);

/** Plain, readable email with one button. */
export function actionEmail(opts: { heading: string; body: string; button: string; url: string; footer: string }) {
  const html = `<!doctype html><html><body style="margin:0;background:#f6f5f3;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#111114">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:40px 16px">
<table width="480" cellpadding="0" cellspacing="0" style="max-width:480px;background:#fff;border-radius:12px;border:1px solid #e7e5e4">
<tr><td style="padding:32px">
<img src="${appUrl()}/icon.png" width="36" height="36" alt="Postkite" style="border-radius:9px;display:block;margin-bottom:24px">
<h1 style="font-size:20px;margin:0 0 12px">${esc(opts.heading)}</h1>
<p style="font-size:15px;line-height:1.6;color:#44403c;margin:0 0 24px">${esc(opts.body)}</p>
<a href="${esc(opts.url)}" style="display:inline-block;background:#e0306a;color:#fff;text-decoration:none;font-weight:600;font-size:15px;padding:12px 20px;border-radius:8px">${esc(opts.button)}</a>
<p style="font-size:13px;line-height:1.5;color:#78716c;margin:24px 0 0">${esc(opts.footer)}<br><br>Or paste this link into your browser:<br><span style="word-break:break-all">${esc(opts.url)}</span></p>
</td></tr></table></td></tr></table></body></html>`;
  const text = `${opts.heading}\n\n${opts.body}\n\n${opts.button}: ${opts.url}\n\n${opts.footer}`;
  return { html, text };
}
