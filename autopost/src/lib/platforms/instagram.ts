import type { PlatformDefinition } from "./types";
import { PublishError, hasMediaPublicUrl } from "./types";
import { graph, sleep } from "./meta";
import { tokenCredentials } from "@/lib/oauth";

/**
 * Instagram via "Instagram API with Instagram Login" (Business/Creator account, no Facebook Page needed).
 * Flow: create media container (Instagram pulls the file from a PUBLIC url) → wait until FINISHED → media_publish.
 * Tokens are long-lived (60 days) and refreshed automatically when < 7 days remain.
 */
const VERSION = process.env.META_GRAPH_VERSION || "v23.0";
const IG = `https://graph.instagram.com/${VERSION}`;
const ig = <T>(path: string, opts: Parameters<typeof graph>[1] = {}) => graph<T>(path, { ...opts, base: IG });

export const instagram: PlatformDefinition = {
  id: "instagram",
  name: "Instagram",
  color: "bg-gradient-to-r from-fuchsia-500 via-pink-500 to-orange-400 text-white",
  auth: "oauth",
  maxCaptionLength: 2200,
  supports: { text: false, image: true, video: true },
  requiresMedia: true,
  setupHint: "Requires an Instagram Business or Creator account (free to switch in the Instagram app).",
  oauth: {
    authorizeUrl: "https://www.instagram.com/oauth/authorize",
    tokenUrl: "https://api.instagram.com/oauth/access_token",
    scopes: ["instagram_business_basic", "instagram_business_content_publish"],
    scopeSeparator: ",",
    clientIdEnv: "INSTAGRAM_APP_ID",
    clientSecretEnv: "INSTAGRAM_APP_SECRET",
    extraAuthParams: { enable_fb_login: "0", force_authentication: "1" },
    async exchangeCode({ code, redirectUri, clientId, clientSecret }) {
      // 1) short-lived token
      const res = await fetch("https://api.instagram.com/oauth/access_token", {
        method: "POST",
        body: new URLSearchParams({
          client_id: clientId,
          client_secret: clientSecret,
          grant_type: "authorization_code",
          redirect_uri: redirectUri,
          code,
        }),
      });
      const raw = (await res.json().catch(() => ({}))) as {
        access_token?: string;
        data?: { access_token: string }[];
        error_message?: string;
        error?: { message?: string };
      };
      const short = raw.access_token ?? raw.data?.[0]?.access_token;
      if (!res.ok || !short) throw new PublishError(`Instagram token error: ${raw.error_message ?? raw.error?.message ?? res.status}`);
      // 2) long-lived token (60 days)
      const long = await graph<{ access_token: string; expires_in: number }>("/access_token", {
        base: "https://graph.instagram.com",
        params: { grant_type: "ig_exchange_token", client_secret: clientSecret, access_token: short },
      });
      return { access_token: long.access_token, expires_in: long.expires_in };
    },
    refreshWindowMs: 7 * 24 * 3600_000,
    async refresh(c) {
      const r = await graph<{ access_token: string; expires_in: number }>("/refresh_access_token", {
        base: "https://graph.instagram.com",
        params: { grant_type: "ig_refresh_token", access_token: c.accessToken },
      });
      return tokenCredentials(r);
    },
    async onConnected(t) {
      const me = await ig<{ id: string; user_id?: string; username: string }>("/me", {
        params: { fields: "id,user_id,username", access_token: t.access_token },
      });
      return {
        label: `@${me.username}`,
        credentials: { ...tokenCredentials(t), igUserId: me.user_id ?? me.id, username: me.username },
      };
    },
  },
  async publish({ caption, media, credentials: c }) {
    if (!media) throw new PublishError("Instagram requires an image or video");
    if (!hasMediaPublicUrl(media))
      throw new PublishError("Instagram fetches media from a public URL – enable Vercel Blob (BLOB_READ_WRITE_TOKEN)");
    if (media.type === "image" && media.mime !== "image/jpeg")
      throw new PublishError("Instagram only accepts JPEG images – save the image as .jpg and try again");

    const token = c.accessToken;
    const container = await ig<{ id: string }>(`/${c.igUserId}/media`, {
      method: "POST",
      params:
        media.type === "video"
          ? { media_type: "REELS", video_url: media.publicUrl, caption, access_token: token }
          : { image_url: media.publicUrl, caption, access_token: token },
    });

    // Wait for Instagram to process the upload (videos can take a while)
    for (let i = 0; i < 50; i++) {
      const s = await ig<{ status_code: string; status?: string }>(`/${container.id}`, {
        params: { fields: "status_code,status", access_token: token },
      });
      if (s.status_code === "FINISHED") break;
      if (s.status_code === "ERROR" || s.status_code === "EXPIRED")
        throw new PublishError(`Instagram rejected the media: ${s.status ?? s.status_code}`);
      if (i === 49) throw new PublishError("Instagram took too long to process the video", true);
      await sleep(5000);
    }

    const pub = await ig<{ id: string }>(`/${c.igUserId}/media_publish`, {
      method: "POST",
      params: { creation_id: container.id, access_token: token },
    });
    const info = await ig<{ permalink?: string }>(`/${pub.id}`, { params: { fields: "permalink", access_token: token } }).catch(
      () => ({}) as { permalink?: string }
    );
    return { externalId: pub.id, externalUrl: info.permalink };
  },
};
