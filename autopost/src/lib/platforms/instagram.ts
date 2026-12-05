import type { PlatformDefinition } from "./types";
import { simulatePublish } from "./simulated";

/**
 * Instagram — SIMULATED.
 * Real flow (Instagram Graph API, Business/Creator account linked to a FB Page):
 *   1. POST /{ig-user-id}/media  { image_url | video_url (+media_type=REELS), caption }  → container id
 *      (media must be reachable at a PUBLIC url → use media.publicUrl, needs APP_URL public)
 *   2. Poll GET /{container-id}?fields=status_code until FINISHED (video)
 *   3. POST /{ig-user-id}/media_publish { creation_id }
 */
export const instagram: PlatformDefinition = {
  id: "instagram",
  name: "Instagram",
  color: "bg-gradient-to-r from-fuchsia-500 via-pink-500 to-orange-400 text-white",
  integration: "simulated",
  maxCaptionLength: 2200,
  supports: { text: false, image: true, video: true },
  requiresMedia: true,
  credentialFields: [
    { key: "igUserId", label: "IG User ID" },
    { key: "accessToken", label: "Access token", type: "password" },
  ],
  setupHint: "Krever Meta-app + Business/Creator-konto. Simulert inntil videre.",
  publish: (input) => simulatePublish(instagram, input, (id) => `https://www.instagram.com/p/${id}/`),
};
