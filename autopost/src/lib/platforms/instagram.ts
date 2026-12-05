import type { PlatformDefinition } from "./types";
import { PublishError, hasMediaPublicUrl } from "./types";
import { graph, listPages, metaOAuth, sleep } from "./meta";

/**
 * Instagram (Business/Creator account linked to a Facebook Page) via the Graph API.
 * Flow: create media container (Instagram pulls the file from a PUBLIC url) → wait until FINISHED → media_publish.
 */
export const instagram: PlatformDefinition = {
  id: "instagram",
  name: "Instagram",
  color: "bg-gradient-to-r from-fuchsia-500 via-pink-500 to-orange-400 text-white",
  auth: "oauth",
  maxCaptionLength: 2200,
  supports: { text: false, image: true, video: true },
  requiresMedia: true,
  setupHint: "Krever Instagram Business/Creator-konto koblet til en Facebook-side.",
  oauth: metaOAuth(
    ["pages_show_list", "pages_read_engagement", "instagram_basic", "instagram_content_publish", "business_management"],
    async (t) => {
      const pages = await listPages(t.access_token);
      const page = pages.find((p) => p.instagram_business_account);
      if (!page?.instagram_business_account)
        throw new PublishError("Fant ingen Instagram Business-konto. Koble Instagram til en Facebook-side først.");
      const ig = page.instagram_business_account;
      return {
        label: ig.username ? `@${ig.username}` : page.name,
        credentials: { igUserId: ig.id, accessToken: page.access_token, username: ig.username ?? "" },
      };
    }
  ),
  async publish({ caption, media, credentials: c }) {
    if (!media) throw new PublishError("Instagram krever bilde eller video");
    if (!hasMediaPublicUrl(media))
      throw new PublishError("Instagram henter media fra en offentlig URL – aktiver Vercel Blob (BLOB_READ_WRITE_TOKEN)");
    if (media.type === "image" && media.mime !== "image/jpeg")
      throw new PublishError("Instagram godtar kun JPEG-bilder via API-et");

    const token = c.accessToken;
    const container = await graph<{ id: string }>(`/${c.igUserId}/media`, {
      method: "POST",
      params:
        media.type === "video"
          ? { media_type: "REELS", video_url: media.publicUrl, caption, access_token: token }
          : { image_url: media.publicUrl, caption, access_token: token },
    });

    // Wait for Instagram to process the upload (videos can take a while)
    for (let i = 0; i < 50; i++) {
      const s = await graph<{ status_code: string; status?: string }>(`/${container.id}`, {
        params: { fields: "status_code,status", access_token: token },
      });
      if (s.status_code === "FINISHED") break;
      if (s.status_code === "ERROR" || s.status_code === "EXPIRED")
        throw new PublishError(`Instagram avviste mediet: ${s.status ?? s.status_code}`);
      if (i === 49) throw new PublishError("Instagram brukte for lang tid på å behandle videoen", true);
      await sleep(5000);
    }

    const pub = await graph<{ id: string }>(`/${c.igUserId}/media_publish`, {
      method: "POST",
      params: { creation_id: container.id, access_token: token },
    });
    const info = await graph<{ permalink?: string }>(`/${pub.id}`, { params: { fields: "permalink", access_token: token } }).catch(
      () => ({}) as { permalink?: string }
    );
    return { externalId: pub.id, externalUrl: info.permalink };
  },
};
