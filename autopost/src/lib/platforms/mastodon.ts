import type { PlatformDefinition } from "./types";
import { blobFrom, fetchJson } from "./http";

/** Mastodon (any instance) with a personal access token. Supports image + video. */
export const mastodon: PlatformDefinition = {
  id: "mastodon",
  name: "Mastodon",
  color: "bg-violet-600 text-white",
  integration: "live",
  maxCaptionLength: 500,
  supports: { text: true, image: true, video: true },
  credentialFields: [
    { key: "instanceUrl", label: "Instans-URL", type: "url", placeholder: "https://mastodon.social" },
    { key: "accessToken", label: "Access token", type: "password", help: "Innstillinger → Utvikling → Ny applikasjon (scope: write)" },
  ],
  async publish({ caption, media, credentials }) {
    const base = credentials.instanceUrl.replace(/\/$/, "");
    const auth = { authorization: `Bearer ${credentials.accessToken}` };
    const mediaIds: string[] = [];
    if (media) {
      const form = new FormData();
      form.append("file", blobFrom(await media.getBuffer(), media.mime), media.filename);
      let m = await fetchJson<{ id: string; url: string | null }>(`${base}/api/v2/media`, {
        method: "POST",
        headers: auth,
        body: form,
        label: "Mastodon media",
      });
      // Video is processed async — poll until ready (max ~60s)
      for (let i = 0; !m.url && i < 30; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        m = await fetchJson(`${base}/api/v1/media/${m.id}`, { headers: auth, label: "Mastodon media" });
      }
      mediaIds.push(m.id);
    }
    const status = await fetchJson<{ id: string; url: string }>(`${base}/api/v1/statuses`, {
      method: "POST",
      headers: { ...auth, "content-type": "application/json" },
      body: JSON.stringify({ status: caption, media_ids: mediaIds }),
      label: "Mastodon",
    });
    return { externalId: status.id, externalUrl: status.url };
  },
  async verify(c) {
    try {
      const r = await fetchJson<{ acct: string }>(`${c.instanceUrl.replace(/\/$/, "")}/api/v1/accounts/verify_credentials`, {
        headers: { authorization: `Bearer ${c.accessToken}` },
        label: "Mastodon",
      });
      return { ok: true, message: `Logget inn som @${r.acct}` };
    } catch (e) {
      return { ok: false, message: (e as Error).message };
    }
  },
};
