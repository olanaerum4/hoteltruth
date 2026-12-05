import type { PlatformDefinition } from "./types";
import { simulatePublish } from "./simulated";

/**
 * YouTube (Shorts) — SIMULATED.
 * Real flow (YouTube Data API v3):
 *   1. Google OAuth (scope youtube.upload) → access/refresh token
 *   2. POST https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status
 *      body: { snippet: { title, description }, status: { privacyStatus } } → Location header
 *   3. PUT video bytes to Location
 */
export const youtube: PlatformDefinition = {
  id: "youtube",
  name: "YouTube",
  color: "bg-red-600 text-white",
  integration: "simulated",
  maxCaptionLength: 5000,
  supports: { text: false, image: false, video: true },
  requiresMedia: true,
  credentialFields: [{ key: "refreshToken", label: "Refresh token", type: "password" }],
  setupHint: "Krever Google Cloud-prosjekt med YouTube Data API. Simulert inntil videre.",
  publish: (input) => simulatePublish(youtube, input, (id) => `https://youtube.com/shorts/${id}`),
};
