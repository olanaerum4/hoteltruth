/**
 * Smoke-tests every platform's publish() against a mocked HTTP layer that mimics
 * each API's documented responses. Run: npx tsx scripts/test-platforms.ts
 */
import { platforms } from "../src/lib/platforms";
import type { PublishMedia } from "../src/lib/platforms";

type Call = { method: string; url: string; body?: unknown };
const calls: Call[] = [];
const json = (b: unknown, init: ResponseInit = {}) =>
  new Response(JSON.stringify(b), { status: 200, headers: { "content-type": "application/json", ...(init.headers ?? {}) } });

globalThis.fetch = (async (input: RequestInfo | URL, init: RequestInit = {}) => {
  const url = String(input);
  const method = init.method ?? "GET";
  calls.push({ method, url });
  const u = new URL(url);
  const p = u.pathname;
  // Discord
  if (u.hostname === "discord.com") return json({ id: "1", channel_id: "2", guild_id: "3", name: "hook" });
  // Telegram
  if (u.hostname === "api.telegram.org") return json({ ok: true, result: { message_id: 7, chat: { username: "chan" } } });
  // Bluesky
  if (p.endsWith("createSession")) return json({ accessJwt: "jwt", did: "did:plc:x", handle: "me.bsky.social" });
  if (p.endsWith("uploadBlob")) return json({ blob: { ref: "b" } });
  if (p.endsWith("createRecord")) return json({ uri: "at://did:plc:x/app.bsky.feed.post/abc" });
  // Mastodon
  if (p === "/api/v2/media") return json({ id: "m1", url: null });
  if (p.startsWith("/api/v1/media/")) return json({ id: "m1", url: "https://x/m1" });
  if (p === "/api/v1/statuses") return json({ id: "s1", url: "https://masto/s1" });
  // Meta
  if (u.hostname.endsWith("facebook.com") || u.hostname === "graph.instagram.com") {
    if (p.endsWith("/feed") || p.endsWith("/photos")) return json({ id: "p1", post_id: "page_p1" });
    if (p.endsWith("/videos")) return json({ id: "v1" });
    if (p.endsWith("/media")) return json({ id: "container1" });
    if (p.endsWith("/container1")) return json({ status_code: "FINISHED" });
    if (p.endsWith("/media_publish")) return json({ id: "ig1" });
    if (p.endsWith("/ig1")) return json({ permalink: "https://instagram.com/p/ig1" });
  }
  // YouTube
  if (u.hostname === "www.googleapis.com" && p.startsWith("/upload/"))
    return new Response("", { status: 200, headers: { location: "https://upload.example/session" } });
  if (u.hostname === "upload.example") return json({ id: "yt1" });
  // TikTok
  if (u.hostname === "open.tiktokapis.com") {
    if (p.endsWith("/video/init/")) return json({ data: { publish_id: "pub1", upload_url: "https://tt-upload.example/u" }, error: { code: "ok" } });
    if (p.endsWith("/content/init/")) return json({ data: { publish_id: "pub2" }, error: { code: "ok" } });
    if (p.endsWith("/status/fetch/")) return json({ data: { status: "PUBLISH_COMPLETE", publicaly_available_post_id: [123] }, error: { code: "ok" } });
  }
  if (u.hostname === "tt-upload.example") return new Response(null, { status: 201 });
  // X
  if (u.hostname === "api.x.com") {
    if (p.endsWith("/initialize")) return json({ data: { id: "xm1" } });
    if (p.endsWith("/append")) return new Response(null, { status: 204 }).ok ? json({}) : json({});
    if (p.endsWith("/finalize")) return json({ data: { id: "xm1", processing_info: { state: "pending", check_after_secs: 0 } } });
    if (p === "/2/media/upload") return json({ data: { processing_info: { state: "succeeded" } } });
    if (p === "/2/tweets") return json({ data: { id: "t1" } });
  }
  // LinkedIn
  if (u.hostname === "api.linkedin.com") {
    if (p === "/rest/images") return json({ value: { uploadUrl: "https://li-up.example/i", image: "urn:li:image:1" } });
    if (p === "/rest/videos" && u.search.includes("initializeUpload"))
      return json({
        value: {
          video: "urn:li:video:1",
          uploadToken: "",
          uploadInstructions: [
            { uploadUrl: "https://li-up.example/v1", firstByte: 0, lastByte: 4 },
            { uploadUrl: "https://li-up.example/v2", firstByte: 5, lastByte: 9 },
          ],
        },
      });
    if (p === "/rest/videos") return json({});
    if (p.startsWith("/rest/videos/")) return json({ status: "AVAILABLE" });
    if (p === "/rest/posts") return new Response(null, { status: 201, headers: { "x-restli-id": "urn:li:share:9" } });
  }
  if (u.hostname === "li-up.example") return new Response(null, { status: 201, headers: { etag: `etag-${p}` } });
  return new Response(`unmocked ${method} ${url}`, { status: 599 });
}) as typeof fetch;

const media = (type: "image" | "video"): PublishMedia => ({
  type,
  mime: type === "video" ? "video/mp4" : "image/jpeg",
  filename: type === "video" ? "a.mp4" : "a.jpg",
  getBuffer: async () => Buffer.from("0123456789"),
  publicUrl: `https://abc.public.blob.vercel-storage.com/a.${type === "video" ? "mp4" : "jpg"}`,
});

const creds: Record<string, Record<string, string>> = {
  discord: { webhookUrl: "https://discord.com/api/webhooks/1/x" },
  telegram: { botToken: "t", chatId: "@c" },
  bluesky: { handle: "me", appPassword: "p" },
  mastodon: { instanceUrl: "https://masto.example", accessToken: "t" },
  facebook: { pageId: "123", accessToken: "t" },
  instagram: { igUserId: "456", accessToken: "t" },
  youtube: { accessToken: "t" },
  tiktok: { accessToken: "t" },
  x: { accessToken: "t", username: "me" },
  linkedin: { accessToken: "t", authorUrn: "urn:li:person:1" },
};

let failed = 0;
(async () => {
  for (const p of platforms) {
    const variants: (PublishMedia | undefined)[] = [];
    if (p.supports.text && !p.requiresMedia) variants.push(undefined);
    if (p.supports.image) variants.push(media("image"));
    if (p.supports.video) variants.push(media("video"));
    for (const m of variants) {
      calls.length = 0;
      const label = `${p.name.padEnd(10)} ${m?.type ?? "text"}`;
      try {
        const r = await p.publish({ caption: "Hei (test) #mvp", media: m, credentials: creds[p.id] });
        const bad = calls.find((c) => c.url.includes("unmocked"));
        if (bad) throw new Error(`unmocked call ${bad.url}`);
        console.log(`✓ ${label} → ${r.externalId} ${r.externalUrl ?? ""} (${calls.length} kall)`);
      } catch (e) {
        failed++;
        console.log(`✗ ${label} → ${(e as Error).message}\n    ${calls.map((c) => `${c.method} ${c.url}`).join("\n    ")}`);
      }
    }
  }
  process.exit(failed ? 1 : 0);
})();
