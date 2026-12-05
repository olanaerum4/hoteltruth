import type { PlatformDefinition } from "./types";
import { simulatePublish } from "./simulated";

/**
 * X (Twitter) — SIMULATED.
 * Real flow (API v2, OAuth 2.0 user context, paid tier needed for volume):
 *   media: POST https://api.x.com/2/media/upload (chunked INIT/APPEND/FINALIZE for video)
 *   post:  POST https://api.x.com/2/tweets { text, media: { media_ids } }
 */
export const x: PlatformDefinition = {
  id: "x",
  name: "X",
  color: "bg-neutral-900 text-white",
  integration: "simulated",
  maxCaptionLength: 280,
  supports: { text: true, image: true, video: true },
  credentialFields: [{ key: "accessToken", label: "OAuth2 access token", type: "password" }],
  setupHint: "Krever X-utviklerkonto (betalt nivå for posting i volum). Simulert inntil videre.",
  publish: (input) => simulatePublish(x, input, (id) => `https://x.com/i/status/${id}`),
};
