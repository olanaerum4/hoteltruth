import type { PlatformDefinition, PlatformId } from "./types";
import { discord } from "./discord";
import { telegram } from "./telegram";
import { bluesky } from "./bluesky";
import { mastodon } from "./mastodon";
import { x } from "./x";
import { instagram } from "./instagram";
import { tiktok } from "./tiktok";
import { youtube } from "./youtube";
import { facebook } from "./facebook";
import { linkedin } from "./linkedin";

/** Platforms that are implemented but not offered in the UI for now (e.g. X: the paid API isn't worth it yet). */
const HIDDEN: PlatformId[] = ["x"];

/** Registry — order here is the order shown in the UI. */
const registry: PlatformDefinition[] = [
  tiktok,
  instagram,
  youtube,
  facebook,
  x,
  linkedin,
  discord,
  telegram,
  bluesky,
  mastodon,
];

/** Visible platforms (UI + new posts). */
export const platforms: PlatformDefinition[] = registry.filter((p) => !HIDDEN.includes(p.id));

// Hidden platforms stay resolvable so existing deliveries and accounts keep working.
const byId = new Map(registry.map((p) => [p.id, p]));

export function getPlatform(id: string): PlatformDefinition | undefined {
  return byId.get(id as PlatformId);
}

export function isPlatformId(id: string): id is PlatformId {
  return platforms.some((p) => p.id === id);
}

/** Serializable subset for client components. */
export type PlatformInfo = Omit<PlatformDefinition, "publish" | "verify" | "oauth"> & {
  /** OAuth platforms: whether the app keys are configured on the server. */
  oauthReady: boolean;
  oauthEnv?: [string, string];
};

export function platformInfo(p: PlatformDefinition): PlatformInfo {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { publish, verify, oauth, ...rest } = p;
  return {
    ...rest,
    oauthReady: !!oauth && !!process.env[oauth.clientIdEnv] && !!process.env[oauth.clientSecretEnv],
    oauthEnv: oauth ? [oauth.clientIdEnv, oauth.clientSecretEnv] : undefined,
  };
}

export * from "./types";
