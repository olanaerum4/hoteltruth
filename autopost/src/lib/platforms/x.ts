import type { PlatformDefinition } from "./types";
import { PublishError } from "./types";
import { blobFrom, fetchJson } from "./http";
import { tokenCredentials } from "@/lib/oauth";

const API = "https://api.x.com/2";
const CHUNK = 4 * 1024 * 1024;

/** X (Twitter) API v2: OAuth 2.0 PKCE, chunked media upload, POST /2/tweets. */
export const x: PlatformDefinition = {
  id: "x",
  name: "X",
  color: "bg-neutral-900 text-white",
  auth: "oauth",
  maxCaptionLength: 280,
  supports: { text: true, image: true, video: true },
  setupHint: "Krever X-utviklerkonto. Posting med bilder/video krever et betalt API-nivå.",
  oauth: {
    authorizeUrl: "https://x.com/i/oauth2/authorize",
    tokenUrl: `${API}/oauth2/token`,
    scopes: ["tweet.read", "tweet.write", "users.read", "media.write", "offline.access"],
    clientIdEnv: "X_CLIENT_ID",
    clientSecretEnv: "X_CLIENT_SECRET",
    pkce: true,
    tokenAuth: "basic",
    async onConnected(t) {
      const me = await fetchJson<{ data: { id: string; username: string } }>(`${API}/users/me`, {
        headers: { authorization: `Bearer ${t.access_token}` },
        label: "X",
      });
      return { label: `@${me.data.username}`, credentials: { ...tokenCredentials(t), userId: me.data.id, username: me.data.username } };
    },
  },
  async publish({ caption, media, credentials: c }) {
    const auth = { authorization: `Bearer ${c.accessToken}` };
    const mediaIds: string[] = [];

    if (media) {
      const buf = await media.getBuffer();
      const category = media.type === "video" ? "tweet_video" : media.mime === "image/gif" ? "tweet_gif" : "tweet_image";
      const init = await fetchJson<{ data: { id: string } }>(`${API}/media/upload/initialize`, {
        method: "POST",
        headers: { ...auth, "content-type": "application/json" },
        body: JSON.stringify({ media_type: media.mime, total_bytes: buf.length, media_category: category }),
        label: "X media init",
      });
      const id = init.data.id;
      for (let i = 0, seg = 0; i < buf.length; i += CHUNK, seg++) {
        const form = new FormData();
        form.append("segment_index", String(seg));
        form.append("media", blobFrom(buf.subarray(i, i + CHUNK), "application/octet-stream"), "chunk");
        await fetchJson(`${API}/media/upload/${id}/append`, { method: "POST", headers: auth, body: form, label: "X media append" });
      }
      type Proc = { data: { processing_info?: { state: string; check_after_secs?: number; error?: { message?: string } } } };
      let fin = await fetchJson<Proc>(`${API}/media/upload/${id}/finalize`, { method: "POST", headers: auth, label: "X media finalize" });
      for (let i = 0; i < 60 && fin.data.processing_info && ["pending", "in_progress"].includes(fin.data.processing_info.state); i++) {
        await new Promise((r) => setTimeout(r, (fin.data.processing_info?.check_after_secs ?? 3) * 1000));
        fin = await fetchJson<Proc>(`${API}/media/upload?command=STATUS&media_id=${id}`, { headers: auth, label: "X media status" });
      }
      if (fin.data.processing_info?.state === "failed")
        throw new PublishError(`X avviste mediet: ${fin.data.processing_info.error?.message ?? "ukjent"}`);
      mediaIds.push(id);
    }

    const tweet = await fetchJson<{ data: { id: string } }>(`${API}/tweets`, {
      method: "POST",
      headers: { ...auth, "content-type": "application/json" },
      body: JSON.stringify({ text: caption, ...(mediaIds.length ? { media: { media_ids: mediaIds } } : {}) }),
      label: "X",
    });
    return { externalId: tweet.data.id, externalUrl: `https://x.com/${c.username || "i"}/status/${tweet.data.id}` };
  },
};
