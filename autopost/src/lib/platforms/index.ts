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

/** Registry — order here is the order shown in the UI. */
export const platforms: PlatformDefinition[] = [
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

const byId = new Map(platforms.map((p) => [p.id, p]));

export function getPlatform(id: string): PlatformDefinition | undefined {
  return byId.get(id as PlatformId);
}

export function isPlatformId(id: string): id is PlatformId {
  return byId.has(id as PlatformId);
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
