import type { PlatformDefinition } from "./types";
import { simulatePublish } from "./simulated";

/**
 * TikTok — SIMULATED.
 * Real flow (Content Posting API, requires app audit for public posts):
 *   1. OAuth 2.0 (scope video.publish) → access token
 *   2. POST https://open.tiktokapis.com/v2/post/publish/video/init/  (source: FILE_UPLOAD or PULL_FROM_URL)
 *   3. PUT chunks to upload_url
 *   4. Poll /v2/post/publish/status/fetch/
 */
export const tiktok: PlatformDefinition = {
  id: "tiktok",
  name: "TikTok",
  color: "bg-black text-white",
  integration: "simulated",
  maxCaptionLength: 2200,
  supports: { text: false, image: true, video: true },
  requiresMedia: true,
  credentialFields: [{ key: "accessToken", label: "Access token", type: "password" }],
  setupHint: "Krever TikTok-utviklerapp + godkjenning (audit). Simulert inntil videre.",
  publish: (input) => simulatePublish(tiktok, input, (id) => `https://www.tiktok.com/@demo/video/${id}`),
};
