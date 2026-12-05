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
}

export interface PublishResult {
  externalId?: string;
  externalUrl?: string;
}

export interface PlatformDefinition {
  id: PlatformId;
  name: string;
  /** Tailwind classes for the platform chip. */
  color: string;
  /** "live" = real API call implemented. "simulated" = mock only, ready for a real integration. */
  integration: "live" | "simulated";
  maxCaptionLength: number;
  supports: { text: boolean; image: boolean; video: boolean };
  /** Media is mandatory (e.g. TikTok, YouTube, Instagram). */
  requiresMedia?: boolean;
  credentialFields: CredentialField[];
  /** Short setup guide shown on the accounts page. */
  setupHint?: string;
  publish(input: PublishInput): Promise<PublishResult>;
  /** Optional: verify credentials when the user connects the account. */
  verify?(credentials: Record<string, string>): Promise<{ ok: boolean; message?: string }>;
}

export class PublishError extends Error {
  constructor(message: string, public retryable = false) {
    super(message);
  }
}
