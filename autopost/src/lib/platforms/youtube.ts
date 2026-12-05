import type { PlatformDefinition } from "./types";
import { PublishError } from "./types";
import { fetchJson } from "./http";
import { tokenCredentials } from "@/lib/oauth";

/** YouTube (Shorts when vertical & < 60s) via YouTube Data API v3 resumable upload. */
export const youtube: PlatformDefinition = {
  id: "youtube",
  name: "YouTube",
  color: "bg-red-600 text-white",
  auth: "oauth",
  maxCaptionLength: 5000,
  supports: { text: false, image: false, video: true },
  requiresMedia: true,
  setupHint: "Sign in with the Google account that owns the channel.",
  oauth: {
    authorizeUrl: "https://accounts.google.com/o/oauth2/v2/auth",
    tokenUrl: "https://oauth2.googleapis.com/token",
    scopes: ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"],
    clientIdEnv: "GOOGLE_CLIENT_ID",
    clientSecretEnv: "GOOGLE_CLIENT_SECRET",
    pkce: true,
    extraAuthParams: { access_type: "offline", prompt: "consent", include_granted_scopes: "true" },
    async onConnected(t) {
      const r = await fetchJson<{ items?: { id: string; snippet: { title: string } }[] }>(
        "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
        { headers: { authorization: `Bearer ${t.access_token}` }, label: "YouTube" }
      );
      const ch = r.items?.[0];
      if (!ch) throw new PublishError("This Google account has no YouTube channel");
      return { label: ch.snippet.title, credentials: { ...tokenCredentials(t), channelId: ch.id } };
    },
  },
  async publish({ caption, media, credentials: c }) {
    if (!media || media.type !== "video") throw new PublishError("YouTube requires a video");
    const buf = await media.getBuffer();
    const firstLine = caption.split("\n")[0].trim();
    const title = (firstLine || media.filename).slice(0, 100);

    const init = await fetch("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", {
      method: "POST",
      headers: {
        authorization: `Bearer ${c.accessToken}`,
        "content-type": "application/json; charset=UTF-8",
        "x-upload-content-length": String(buf.length),
        "x-upload-content-type": media.mime,
      },
      body: JSON.stringify({
        snippet: { title, description: caption, categoryId: "22" },
        status: { privacyStatus: process.env.YOUTUBE_PRIVACY || "public", selfDeclaredMadeForKids: false },
      }),
    });
    const location = init.headers.get("location");
    if (!init.ok || !location) throw new PublishError(`YouTube init failed (${init.status}): ${(await init.text()).slice(0, 300)}`, init.status >= 500);

    const video = await fetchJson<{ id: string }>(location, {
      method: "PUT",
      headers: { "content-type": media.mime, "content-length": String(buf.length) },
      body: new Uint8Array(buf),
      label: "YouTube upload",
    });
    return { externalId: video.id, externalUrl: `https://www.youtube.com/watch?v=${video.id}` };
  },
};
