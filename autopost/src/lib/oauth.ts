import { createHash, randomBytes } from "node:crypto";
import type { PlatformDefinition, TokenSet } from "@/lib/platforms/types";
import { PublishError } from "@/lib/platforms/types";
import { appUrl } from "@/lib/media-url";

export function redirectUri(platformId: string) {
  return `${appUrl()}/api/oauth/${platformId}/callback`;
}

export function oauthClient(def: PlatformDefinition) {
  const o = def.oauth;
  if (!o) return null;
  const clientId = process.env[o.clientIdEnv];
  const clientSecret = process.env[o.clientSecretEnv];
  return clientId && clientSecret ? { clientId, clientSecret } : null;
}

export const isOAuthConfigured = (def: PlatformDefinition) => !!oauthClient(def);

export function buildAuthorizeUrl(def: PlatformDefinition) {
  const o = def.oauth!;
  const client = oauthClient(def)!;
  const state = randomBytes(24).toString("base64url");
  const verifier = o.pkce ? randomBytes(48).toString("base64url") : undefined;
  const url = new URL(o.authorizeUrl);
  url.searchParams.set(o.clientIdParam ?? "client_id", client.clientId);
  url.searchParams.set("redirect_uri", redirectUri(def.id));
  url.searchParams.set("response_type", "code");
  url.searchParams.set("scope", o.scopes.join(o.scopeSeparator ?? " "));
  url.searchParams.set("state", state);
  if (verifier) {
    url.searchParams.set("code_challenge", createHash("sha256").update(verifier).digest("base64url"));
    url.searchParams.set("code_challenge_method", "S256");
  }
  for (const [k, v] of Object.entries(o.extraAuthParams ?? {})) url.searchParams.set(k, v);
  return { url: url.toString(), state, verifier };
}

async function tokenRequest(def: PlatformDefinition, params: Record<string, string>): Promise<TokenSet> {
  const o = def.oauth!;
  const client = oauthClient(def)!;
  const headers: Record<string, string> = { "content-type": "application/x-www-form-urlencoded", accept: "application/json" };
  const body = new URLSearchParams(params);
  if (o.tokenAuth === "basic") {
    headers.authorization = `Basic ${Buffer.from(`${client.clientId}:${client.clientSecret}`).toString("base64")}`;
    body.set("client_id", client.clientId);
  } else {
    body.set(o.clientIdParam ?? "client_id", client.clientId);
    body.set("client_secret", client.clientSecret);
  }
  const res = await fetch(o.tokenUrl, { method: "POST", headers, body });
  const json = (await res.json().catch(() => ({}))) as TokenSet & { error?: unknown; error_description?: string };
  if (!res.ok || !json.access_token) {
    throw new PublishError(`${def.name} token-feil: ${json.error_description ?? JSON.stringify(json.error ?? json).slice(0, 300)}`);
  }
  return json;
}

export async function exchangeCode(def: PlatformDefinition, code: string, verifier?: string): Promise<TokenSet> {
  const o = def.oauth!;
  const client = oauthClient(def)!;
  if (o.exchangeCode) return o.exchangeCode({ code, redirectUri: redirectUri(def.id), ...client });
  return tokenRequest(def, {
    grant_type: "authorization_code",
    code,
    redirect_uri: redirectUri(def.id),
    ...(verifier ? { code_verifier: verifier } : {}),
  });
}

/** Standard credential fields from a token response. */
export function tokenCredentials(t: TokenSet): Record<string, string> {
  return {
    accessToken: t.access_token,
    ...(t.refresh_token ? { refreshToken: t.refresh_token } : {}),
    ...(t.expires_in ? { expiresAt: String(Date.now() + Number(t.expires_in) * 1000) } : {}),
  };
}

/**
 * Refreshes the access token if it expires within 5 minutes.
 * Returns the (possibly updated) credentials and whether they changed.
 */
export async function refreshIfNeeded(def: PlatformDefinition, creds: Record<string, string>) {
  const custom = def.oauth?.refresh;
  if (custom && creds.expiresAt) {
    if (Number(creds.expiresAt) - Date.now() > (def.oauth?.refreshWindowMs ?? 5 * 60_000)) return { creds, changed: false };
    return { creds: { ...creds, ...(await custom(creds)) }, changed: true };
  }
  if (def.auth !== "oauth" || !creds.refreshToken || !creds.expiresAt) return { creds, changed: false };
  if (Number(creds.expiresAt) - Date.now() > 5 * 60_000) return { creds, changed: false };
  if (!isOAuthConfigured(def)) throw new PublishError(`${def.name}-appen er ikke konfigurert (mangler OAuth-nøkler)`);
  const t = await tokenRequest(def, { grant_type: "refresh_token", refresh_token: creds.refreshToken });
  return { creds: { ...creds, ...tokenCredentials(t), refreshToken: t.refresh_token ?? creds.refreshToken }, changed: true };
}
