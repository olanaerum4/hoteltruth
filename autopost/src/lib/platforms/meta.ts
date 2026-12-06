import type { OAuthConfig, TokenSet } from "./types";
import { PublishError } from "./types";

/** Shared Meta (Facebook + Instagram) Graph API helpers. One Meta app serves both platforms. */
export const GRAPH_VERSION = process.env.META_GRAPH_VERSION || "v23.0";
export const GRAPH = `https://graph.facebook.com/${GRAPH_VERSION}`;

export async function graph<T = Record<string, unknown>>(
  path: string,
  opts: { method?: "GET" | "POST"; params?: Record<string, string>; body?: FormData; base?: string } = {}
): Promise<T> {
  const url = new URL(`${opts.base ?? GRAPH}${path}`);
  let body: URLSearchParams | FormData | undefined = opts.body;
  if (opts.method === "POST" && !body) body = new URLSearchParams(opts.params);
  else for (const [k, v] of Object.entries(opts.params ?? {})) url.searchParams.set(k, v);
  if (opts.body) for (const [k, v] of Object.entries(opts.params ?? {})) opts.body.set(k, v);
  const res = await fetch(url, { method: opts.method ?? "GET", body });
  const json = (await res.json().catch(() => ({}))) as T & { error?: { message: string; code?: number; is_transient?: boolean } };
  if (!res.ok || json.error) {
    const e = json.error;
    throw new PublishError(`Meta: ${e?.message ?? res.status}`, !!e?.is_transient || res.status >= 500);
  }
  return json;
}

type Page = {
  id: string;
  name: string;
  access_token: string;
  instagram_business_account?: { id: string; username?: string };
};

/** Short-lived user token → long-lived user token → page tokens (which then never expire). */
async function metaExchange({ code, redirectUri, clientId, clientSecret }: { code: string; redirectUri: string; clientId: string; clientSecret: string }): Promise<TokenSet> {
  const short = await graph<{ access_token: string }>("/oauth/access_token", {
    params: { client_id: clientId, client_secret: clientSecret, redirect_uri: redirectUri, code },
  });
  const long = await graph<{ access_token: string; expires_in?: number }>("/oauth/access_token", {
    params: { grant_type: "fb_exchange_token", client_id: clientId, client_secret: clientSecret, fb_exchange_token: short.access_token },
  });
  return { access_token: long.access_token, expires_in: long.expires_in };
}

export async function listPages(userToken: string) {
  const r = await graph<{ data: Page[] }>("/me/accounts", {
    params: { access_token: userToken, fields: "id,name,access_token,instagram_business_account{id,username}", limit: "100" },
  });
  return r.data;
}

export function metaOAuth(scopes: string[], onConnected: OAuthConfig["onConnected"]): OAuthConfig {
  return {
    authorizeUrl: `https://www.facebook.com/${GRAPH_VERSION}/dialog/oauth`,
    tokenUrl: `${GRAPH}/oauth/access_token`,
    scopes,
    scopeSeparator: ",",
    clientIdEnv: "META_APP_ID",
    clientSecretEnv: "META_APP_SECRET",
    exchangeCode: metaExchange,
    onConnected,
  };
}

export const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
