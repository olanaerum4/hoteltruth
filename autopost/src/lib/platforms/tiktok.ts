import type { PlatformDefinition } from "./types";
import { PublishError, hasMediaPublicUrl } from "./types";
import { tokenCredentials } from "@/lib/oauth";
import { tiktokOptionsSchema, type TikTokCreatorInfo, type TikTokPrivacy } from "./tiktok-options";

const API = "https://open.tiktokapis.com/v2";
type TT<T> = { data: T; error: { code: string; message: string } };

async function tt<T>(path: string, token: string, body?: unknown, method = "POST"): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: { authorization: `Bearer ${token}`, "content-type": "application/json; charset=UTF-8" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const json = (await res.json().catch(() => ({}))) as TT<T>;
  if (!res.ok || (json.error && json.error.code !== "ok"))
    throw new PublishError(`TikTok: ${json.error?.message || json.error?.code || res.status}`, res.status >= 500 || res.status === 429);
  return json.data;
}

const MB = 1024 * 1024;

/** Required by TikTok before every post: who is posting and what they are allowed to choose. */
export async function queryCreatorInfo(token: string): Promise<TikTokCreatorInfo> {
  const d = await tt<{
    creator_nickname?: string;
    creator_username?: string;
    creator_avatar_url?: string;
    privacy_level_options?: TikTokPrivacy[];
    comment_disabled?: boolean;
    duet_disabled?: boolean;
    stitch_disabled?: boolean;
    max_video_post_duration_sec?: number;
  }>("/post/publish/creator_info/query/", token, {});
  return {
    connected: true,
    nickname: d.creator_nickname,
    username: d.creator_username,
    avatarUrl: d.creator_avatar_url,
    privacyOptions: d.privacy_level_options,
    commentDisabled: d.comment_disabled,
    duetDisabled: d.duet_disabled,
    stitchDisabled: d.stitch_disabled,
    maxVideoSeconds: d.max_video_post_duration_sec,
  };
}

/**
 * TikTok Content Posting API (Direct Post).
 * Note: until your app passes TikTok's audit, posts are forced to SELF_ONLY (private).
 */
export const tiktok: PlatformDefinition = {
  id: "tiktok",
  name: "TikTok",
  color: "bg-black text-white",
  auth: "oauth",
  maxCaptionLength: 2200,
  supports: { text: false, image: true, video: true },
  requiresMedia: true,
  setupHint: "Until your TikTok app passes audit, posts are private (only you).",
  oauth: {
    authorizeUrl: "https://www.tiktok.com/v2/auth/authorize/",
    tokenUrl: `${API}/oauth/token/`,
    scopes: ["user.info.basic", "video.publish", "video.upload"],
    scopeSeparator: ",",
    clientIdEnv: "TIKTOK_CLIENT_KEY",
    clientSecretEnv: "TIKTOK_CLIENT_SECRET",
    clientIdParam: "client_key",
    async onConnected(t) {
      const d = await tt<{ user: { open_id: string; display_name: string } }>(
        "/user/info/?fields=open_id,display_name",
        t.access_token,
        undefined,
        "GET"
      );
      return { label: d.user.display_name, credentials: { ...tokenCredentials(t), openId: d.user.open_id } };
    },
  },
  async publish({ caption, media, credentials: c, options }) {
    if (!media) throw new PublishError("TikTok requires an image or video");
    const parsed = tiktokOptionsSchema.safeParse(options);
    const o = parsed.success ? parsed.data : undefined;
    const privacy_level = o?.privacy ?? (process.env.TIKTOK_PRIVACY_LEVEL || "SELF_ONLY");
    const brand =
      o?.commercial && (o.yourBrand || o.brandedContent)
        ? { brand_content_toggle: o.brandedContent, brand_organic_toggle: o.yourBrand }
        : {};
    const interaction = { disable_comment: !o?.allowComment, disable_duet: !o?.allowDuet, disable_stitch: !o?.allowStitch };
    let publishId: string;

    if (media.type === "video") {
      const buf = await media.getBuffer();
      const size = buf.length;
      // Chunk rules: 5–64 MB per chunk, last chunk absorbs the remainder; < 64 MB → single chunk.
      const chunkSize = size <= 64 * MB ? size : 10 * MB;
      const chunks = size <= 64 * MB ? 1 : Math.floor(size / chunkSize);
      const init = await tt<{ publish_id: string; upload_url: string }>("/post/publish/video/init/", c.accessToken, {
        post_info: { title: caption, privacy_level, ...interaction, ...brand },
        source_info: { source: "FILE_UPLOAD", video_size: size, chunk_size: chunkSize, total_chunk_count: chunks },
      });
      for (let i = 0; i < chunks; i++) {
        const start = i * chunkSize;
        const end = i === chunks - 1 ? size : start + chunkSize;
        const res = await fetch(init.upload_url, {
          method: "PUT",
          headers: {
            "content-type": media.mime,
            "content-length": String(end - start),
            "content-range": `bytes ${start}-${end - 1}/${size}`,
          },
          body: new Uint8Array(buf.subarray(start, end)),
        });
        if (!res.ok) throw new PublishError(`TikTok upload failed (${res.status})`, true);
      }
      publishId = init.publish_id;
    } else {
      if (!hasMediaPublicUrl(media)) throw new PublishError("TikTok photos are pulled from a public URL – enable Vercel Blob");
      const init = await tt<{ publish_id: string }>("/post/publish/content/init/", c.accessToken, {
        post_info: { title: caption.slice(0, 90), description: caption, privacy_level, disable_comment: interaction.disable_comment, ...brand },
        source_info: { source: "PULL_FROM_URL", photo_cover_index: 0, photo_images: [media.publicUrl] },
        post_mode: "DIRECT_POST",
        media_type: "PHOTO",
      });
      publishId = init.publish_id;
    }

    // Poll status (TikTok processes asynchronously)
    for (let i = 0; i < 24; i++) {
      const s = await tt<{ status: string; fail_reason?: string; publicaly_available_post_id?: (string | number)[] }>(
        "/post/publish/status/fetch/",
        c.accessToken,
        { publish_id: publishId }
      );
      if (s.status === "FAILED") throw new PublishError(`TikTok rejected the post: ${s.fail_reason ?? "unknown"}`);
      if (s.status === "PUBLISH_COMPLETE") {
        const postId = s.publicaly_available_post_id?.[0];
        return { externalId: String(postId ?? publishId), externalUrl: postId ? `https://www.tiktok.com/video/${postId}` : undefined };
      }
      await new Promise((r) => setTimeout(r, 5000));
    }
    // Still processing — TikTok will finish on its own.
    return { externalId: publishId };
  },
};
