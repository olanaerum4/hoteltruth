/** Smoke-tests OAuth code exchange + account lookup + token refresh per platform (mocked HTTP). */
import { platforms } from "../src/lib/platforms";
import { buildAuthorizeUrl, exchangeCode, refreshIfNeeded } from "../src/lib/oauth";

process.env.INSTAGRAM_APP_ID = "cid";
process.env.INSTAGRAM_APP_SECRET = "secret";
for (const k of ["META_APP", "GOOGLE_CLIENT", "TIKTOK_CLIENT", "X_CLIENT", "LINKEDIN_CLIENT"]) {
  process.env[k === "TIKTOK_CLIENT" ? "TIKTOK_CLIENT_KEY" : k === "META_APP" ? "META_APP_ID" : `${k}_ID`] = "cid";
  process.env[k === "META_APP" ? "META_APP_SECRET" : `${k}_SECRET`] = "secret";
}
process.env.APP_URL = "https://autopost.example";

const tokenBodies: string[] = [];
const json = (b: unknown) => new Response(JSON.stringify(b), { headers: { "content-type": "application/json" } });
globalThis.fetch = (async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const u = new URL(String(input));
  const p = u.pathname;
  if (init.body instanceof URLSearchParams) tokenBodies.push(`${u.hostname}: ${init.body.toString()}`);
  if (p.endsWith("/oauth/access_token")) return json({ access_token: "meta-token", expires_in: 5184000 });
  if (u.hostname === "graph.instagram.com" && p.endsWith("/me")) return json({ id: "app1", user_id: "ig1", username: "minbedrift" });
  if (u.hostname === "graph.instagram.com") return json({ access_token: "new-at", expires_in: 5184000 });
  if (p.endsWith("/me/accounts"))
    return json({ data: [{ id: "pg1", name: "Min side", access_token: "page-token", instagram_business_account: { id: "ig1", username: "minbedrift" } }] });
  if (/token|accessToken/.test(p)) return json({ access_token: "new-at", refresh_token: "new-rt", expires_in: 3600 });
  if (p.includes("/youtube/v3/channels")) return json({ items: [{ id: "UC1", snippet: { title: "Min kanal" } }] });
  if (p.includes("/user/info/")) return json({ data: { user: { open_id: "o1", display_name: "TikToker" } }, error: { code: "ok" } });
  if (p === "/2/users/me") return json({ data: { id: "u1", username: "meg" } });
  if (p === "/v2/userinfo") return json({ sub: "abc", name: "Ola Nordmann" });
  return new Response(`unmocked ${u}`, { status: 599 });
}) as typeof fetch;

let failed = 0;
(async () => {
  for (const def of platforms.filter((p) => p.oauth)) {
    try {
      const { url, verifier } = buildAuthorizeUrl(def);
      const a = new URL(url);
      if (!a.searchParams.get("redirect_uri")?.endsWith(`/api/oauth/${def.id}/callback`)) throw new Error("bad redirect_uri");
      tokenBodies.length = 0;
      const tokens = await exchangeCode(def, "the-code", verifier);
      const acc = await def.oauth!.onConnected(tokens);
      let refreshed = "n/a";
      if (def.oauth!.refresh) {
        const r = await refreshIfNeeded(def, { ...acc.credentials, expiresAt: String(Date.now() + 1000) });
        if (!r.changed || r.creds.accessToken !== "new-at") throw new Error("custom refresh failed");
        refreshed = "ok (custom)";
      } else if (acc.credentials.refreshToken) {
        const r = await refreshIfNeeded(def, { ...acc.credentials, expiresAt: String(Date.now() + 1000) });
        if (!r.changed || r.creds.accessToken !== "new-at") throw new Error("refresh failed");
        refreshed = "ok";
      }
      console.log(`✓ ${def.name.padEnd(10)} → «${acc.label}» keys=[${Object.keys(acc.credentials).join(",")}] refresh=${refreshed}`);
      console.log(`    authorize: ${a.origin}${a.pathname} scope=${a.searchParams.get("scope")}${verifier ? " +PKCE" : ""}`);
    } catch (e) {
      failed++;
      console.log(`✗ ${def.name} → ${(e as Error).message}`);
    }
  }
  process.exit(failed ? 1 : 0);
})();
