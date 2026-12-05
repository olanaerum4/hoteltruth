import type { PlatformDefinition } from "./types";
import { PublishError, hasMediaPublicUrl } from "./types";
import { blobFrom } from "./http";
import { GRAPH_VERSION, graph, listPages, metaOAuth } from "./meta";

/** Facebook Page via Graph API. Connects the first Page the user manages (FACEBOOK_PAGE_ID to pick another). */
export const facebook: PlatformDefinition = {
  id: "facebook",
  name: "Facebook",
  color: "bg-blue-700 text-white",
  auth: "oauth",
  maxCaptionLength: 63206,
  supports: { text: true, image: true, video: true },
  setupHint: "Logg inn med Facebook og godkjenn tilgang til siden din.",
  oauth: metaOAuth(["pages_show_list", "pages_manage_posts", "pages_read_engagement"], async (t) => {
    const pages = await listPages(t.access_token);
    const page = pages.find((p) => p.id === process.env.FACEBOOK_PAGE_ID) ?? pages[0];
    if (!page) throw new PublishError("Fant ingen Facebook-side på kontoen. Du må være admin for en side.");
    return { label: page.name, credentials: { pageId: page.id, accessToken: page.access_token } };
  }),
  async publish({ caption, media, credentials: c }) {
    const token = c.accessToken;
    let id: string;
    if (!media) {
      id = (await graph<{ id: string }>(`/${c.pageId}/feed`, { method: "POST", params: { message: caption, access_token: token } })).id;
    } else if (media.type === "image") {
      const f = new FormData();
      if (hasMediaPublicUrl(media)) f.set("url", media.publicUrl);
      else f.set("source", blobFrom(await media.getBuffer(), media.mime), media.filename);
      const r = await graph<{ id: string; post_id?: string }>(`/${c.pageId}/photos`, {
        method: "POST",
        params: { caption, access_token: token },
        body: f,
      });
      id = r.post_id ?? r.id;
    } else {
      const f = new FormData();
      if (hasMediaPublicUrl(media)) f.set("file_url", media.publicUrl);
      else f.set("source", blobFrom(await media.getBuffer(), media.mime), media.filename);
      id = (
        await graph<{ id: string }>(`/${c.pageId}/videos`, {
          method: "POST",
          base: `https://graph-video.facebook.com/${GRAPH_VERSION}`,
          params: { description: caption, access_token: token },
          body: f,
        })
      ).id;
    }
    return { externalId: id, externalUrl: `https://www.facebook.com/${id}` };
  },
};
