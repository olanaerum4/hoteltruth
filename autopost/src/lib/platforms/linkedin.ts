import type { PlatformDefinition } from "./types";
import { PublishError } from "./types";
import { fetchJson } from "./http";
import { tokenCredentials } from "@/lib/oauth";

const REST = "https://api.linkedin.com/rest";

/** LinkedIn API versions are YYYYMM and live ~12 months; use one from two months ago unless pinned. */
function apiVersion() {
  if (process.env.LINKEDIN_VERSION) return process.env.LINKEDIN_VERSION;
  const d = new Date();
  d.setUTCDate(1);
  d.setUTCMonth(d.getUTCMonth() - 2);
  return `${d.getUTCFullYear()}${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

/** LinkedIn "little text" format: reserved characters must be backslash-escaped. */
const escapeCommentary = (s: string) => s.replace(/[\\|{}@[\]()<>#*_~]/g, (m) => `\\${m}`);

/** LinkedIn personal profile posting via Posts API (scope w_member_social). */
export const linkedin: PlatformDefinition = {
  id: "linkedin",
  name: "LinkedIn",
  color: "bg-sky-700 text-white",
  auth: "oauth",
  maxCaptionLength: 3000,
  supports: { text: true, image: true, video: true },
  setupHint: "Needs a LinkedIn app with the “Share on LinkedIn” and “Sign In with LinkedIn using OpenID Connect” products.",
  oauth: {
    authorizeUrl: "https://www.linkedin.com/oauth/v2/authorization",
    tokenUrl: "https://www.linkedin.com/oauth/v2/accessToken",
    scopes: ["openid", "profile", "w_member_social"],
    clientIdEnv: "LINKEDIN_CLIENT_ID",
    clientSecretEnv: "LINKEDIN_CLIENT_SECRET",
    async onConnected(t) {
      const me = await fetchJson<{ sub: string; name?: string }>("https://api.linkedin.com/v2/userinfo", {
        headers: { authorization: `Bearer ${t.access_token}` },
        label: "LinkedIn",
      });
      return { label: me.name ?? "LinkedIn", credentials: { ...tokenCredentials(t), authorUrn: `urn:li:person:${me.sub}` } };
    },
  },
  async publish({ caption, media, credentials: c }) {
    const headers = {
      authorization: `Bearer ${c.accessToken}`,
      "linkedin-version": apiVersion(),
      "x-restli-protocol-version": "2.0.0",
      "content-type": "application/json",
    };
    let mediaUrn: string | undefined;

    if (media) {
      const buf = await media.getBuffer();
      if (media.type === "image") {
        const init = await fetchJson<{ value: { uploadUrl: string; image: string } }>(`${REST}/images?action=initializeUpload`, {
          method: "POST",
          headers,
          body: JSON.stringify({ initializeUploadRequest: { owner: c.authorUrn } }),
          label: "LinkedIn image init",
        });
        const up = await fetch(init.value.uploadUrl, {
          method: "PUT",
          headers: { authorization: headers.authorization, "content-type": media.mime },
          body: new Uint8Array(buf),
        });
        if (!up.ok) throw new PublishError(`LinkedIn image upload failed (${up.status})`, true);
        mediaUrn = init.value.image;
      } else {
        const init = await fetchJson<{
          value: { video: string; uploadToken: string; uploadInstructions: { uploadUrl: string; firstByte: number; lastByte: number }[] };
        }>(`${REST}/videos?action=initializeUpload`, {
          method: "POST",
          headers,
          body: JSON.stringify({
            initializeUploadRequest: { owner: c.authorUrn, fileSizeBytes: buf.length, uploadCaptions: false, uploadThumbnail: false },
          }),
          label: "LinkedIn video init",
        });
        const etags: string[] = [];
        for (const part of init.value.uploadInstructions) {
          const up = await fetch(part.uploadUrl, {
            method: "PUT",
            headers: { "content-type": "application/octet-stream" },
            body: new Uint8Array(buf.subarray(part.firstByte, part.lastByte + 1)),
          });
          if (!up.ok) throw new PublishError(`LinkedIn video upload failed (${up.status})`, true);
          etags.push(up.headers.get("etag") ?? "");
        }
        await fetchJson(`${REST}/videos?action=finalizeUpload`, {
          method: "POST",
          headers,
          body: JSON.stringify({
            finalizeUploadRequest: { video: init.value.video, uploadToken: init.value.uploadToken || "", uploadedPartIds: etags },
          }),
          label: "LinkedIn video finalize",
        });
        // Wait until the video is processed
        for (let i = 0; i < 40; i++) {
          const v = await fetchJson<{ status: string }>(`${REST}/videos/${encodeURIComponent(init.value.video)}`, {
            headers,
            label: "LinkedIn video status",
          });
          if (v.status === "AVAILABLE") break;
          if (v.status === "PROCESSING_FAILED") throw new PublishError("LinkedIn could not process the video");
          await new Promise((r) => setTimeout(r, 4000));
        }
        mediaUrn = init.value.video;
      }
    }

    const res = await fetch(`${REST}/posts`, {
      method: "POST",
      headers,
      body: JSON.stringify({
        author: c.authorUrn,
        commentary: escapeCommentary(caption),
        visibility: "PUBLIC",
        distribution: { feedDistribution: "MAIN_FEED", targetEntities: [], thirdPartyDistributionChannels: [] },
        ...(mediaUrn ? { content: { media: { id: mediaUrn } } } : {}),
        lifecycleState: "PUBLISHED",
        isReshareDisabledByAuthor: false,
      }),
    });
    if (!res.ok) throw new PublishError(`LinkedIn responded ${res.status}: ${(await res.text()).slice(0, 300)}`, res.status >= 500);
    const urn = res.headers.get("x-restli-id") ?? "";
    return { externalId: urn, externalUrl: urn ? `https://www.linkedin.com/feed/update/${urn}/` : undefined };
  },
};
