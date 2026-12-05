import type { PlatformDefinition } from "./types";
import { simulatePublish } from "./simulated";

/**
 * Facebook Page — SIMULATED.
 * Real flow (Graph API with a Page access token):
 *   text:  POST /{page-id}/feed    { message }
 *   image: POST /{page-id}/photos  { url | source, caption }
 *   video: POST /{page-id}/videos  { file_url | source, description }
 */
export const facebook: PlatformDefinition = {
  id: "facebook",
  name: "Facebook",
  color: "bg-blue-700 text-white",
  integration: "simulated",
  maxCaptionLength: 63206,
  supports: { text: true, image: true, video: true },
  credentialFields: [
    { key: "pageId", label: "Page ID" },
    { key: "pageAccessToken", label: "Page access token", type: "password" },
  ],
  setupHint: "Krever Meta-app med pages_manage_posts. Simulert inntil videre.",
  publish: (input) => simulatePublish(facebook, input, (id) => `https://facebook.com/${id}`),
};
