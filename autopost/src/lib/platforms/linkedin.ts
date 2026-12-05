import type { PlatformDefinition } from "./types";
import { simulatePublish } from "./simulated";

/**
 * LinkedIn — SIMULATED.
 * Real flow (Posts API, scope w_member_social):
 *   media: POST /rest/images?action=initializeUpload (or /rest/videos) → PUT bytes
 *   post:  POST /rest/posts { author: urn:li:person:..., commentary, content: { media: { id } } }
 */
export const linkedin: PlatformDefinition = {
  id: "linkedin",
  name: "LinkedIn",
  color: "bg-sky-700 text-white",
  integration: "simulated",
  maxCaptionLength: 3000,
  supports: { text: true, image: true, video: true },
  credentialFields: [
    { key: "authorUrn", label: "Author URN", placeholder: "urn:li:person:xxxx" },
    { key: "accessToken", label: "Access token", type: "password" },
  ],
  setupHint: "Krever LinkedIn-app med Share on LinkedIn. Simulert inntil videre.",
  publish: (input) => simulatePublish(linkedin, input, (id) => `https://www.linkedin.com/feed/update/urn:li:share:${id}`),
};
