/**
 * Platform plugin contract. To add a new platform:
 *   1. Create src/lib/platforms/<id>.ts exporting a PlatformDefinition
 *   2. Register it in src/lib/platforms/index.ts
 * That's it — the UI (accounts page, new-post form) and the publisher pick it up automatically.
 */

export type PlatformId =
  | "discord"
  | "telegram"
  | "bluesky"
  | "mastodon"
  | "x"
  | "instagram"
  | "tiktok"
  | "youtube"
  | "facebook"
  | "linkedin";

export type MediaKind = "image" | "video";

export interface CredentialField {
  key: string;
  label: string;
  type?: "text" | "password" | "url";
  placeholder?: string;
  help?: string;
  optional?: boolean;
}

export interface PublishMedia {
  type: MediaKind;
  mime: string;
  filename: string;
  /** Lazily loads the file bytes (only read when the platform needs them). */
  getBuffer: () => Promise<Buffer>;
  /** Absolute public URL (for APIs that pull media by URL, e.g. Instagram Graph API). */
  publicUrl: string;
}

export interface PublishInput {
  caption: string;
  media?: PublishMedia;
  credentials: Record<string, string>;
  /** Per-platform options chosen in the composer (validated when the post is created). */
  options?: Record<string, unknown>;
}

export interface PublishResult {
  externalId?: string;
  externalUrl?: string;
}

export interface TokenSet {
  access_token: string;
  refresh_token?: string;
  expires_in?: number;
  [k: string]: unknown;
}

export interface ConnectedAccount {
  label: string;
  /** Stored encrypted. Conventional keys: accessToken, refreshToken, expiresAt (epoch ms). */
  credentials: Record<string, string>;
}

/** OAuth 2.0 authorization-code flow. The generic implementation lives in src/lib/oauth.ts. */
export interface OAuthConfig {
  authorizeUrl: string;
  tokenUrl: string;
  scopes: string[];
  scopeSeparator?: string;
  clientIdEnv: string;
  clientSecretEnv: string;
  /** Name of the client id param (TikTok uses "client_key"). */
  clientIdParam?: string;
  pkce?: boolean;
  /** How the client authenticates at the token endpoint. */
  tokenAuth?: "body" | "basic";
  extraAuthParams?: Record<string, string>;
  /** Custom code exchange (e.g. Meta's long-lived token dance). */
  exchangeCode?: (args: { code: string; redirectUri: string; clientId: string; clientSecret: string }) => Promise<TokenSet>;
  /**
   * Custom token refresh for providers without a standard refresh_token grant
   * (e.g. Instagram long-lived tokens). Called when expiresAt is within `refreshWindowMs`.
   */
  refresh?: (credentials: Record<string, string>) => Promise<Record<string, string>>;
  refreshWindowMs?: number;
  /** Turn tokens into a stored account (look up user/page/channel ids). */
  onConnected(tokens: TokenSet): Promise<ConnectedAccount>;
}

export interface PlatformDefinition {
  id: PlatformId;
  name: string;
  /** Tailwind classes for the platform chip. */
  color: string;
  /** How the account is connected: pasted credentials, or OAuth login. */
  auth: "credentials" | "oauth";
  oauth?: OAuthConfig;
  maxCaptionLength: number;
  supports: { text: boolean; image: boolean; video: boolean };
  /** Media is mandatory (e.g. TikTok, YouTube, Instagram). */
  requiresMedia?: boolean;
  /** For auth: "credentials" — fields shown in the connect form. */
  credentialFields?: CredentialField[];
  /** Short setup guide shown on the accounts page. */
  setupHint?: string;
  publish(input: PublishInput): Promise<PublishResult>;
  /** Optional: verify credentials when the user connects the account. */
  verify?(credentials: Record<string, string>): Promise<{ ok: boolean; message?: string }>;
}

export const hasMediaPublicUrl = (m: PublishMedia) => /^https:\/\//.test(m.publicUrl) && !m.publicUrl.includes("localhost");

export class PublishError extends Error {
  constructor(message: string, public retryable = false) {
    super(message);
  }
}
