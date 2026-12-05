import type { PlatformDefinition } from "./types";
import { PublishError } from "./types";
import { fetchJson } from "./http";

type Session = { accessJwt: string; did: string; handle: string };

async function login(service: string, identifier: string, password: string) {
  return fetchJson<Session>(`${service}/xrpc/com.atproto.server.createSession`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ identifier, password }),
    label: "Bluesky",
  });
}

/** Bluesky via AT Protocol with an app password. Images supported; video falls back to an error for now. */
export const bluesky: PlatformDefinition = {
  id: "bluesky",
  name: "Bluesky",
  color: "bg-blue-500 text-white",
  auth: "credentials",
  maxCaptionLength: 300,
  supports: { text: true, image: true, video: false },
  credentialFields: [
    { key: "handle", label: "Handle", placeholder: "deg.bsky.social" },
    { key: "appPassword", label: "App-passord", type: "password", help: "Innstillinger → Personvern og sikkerhet → App-passord" },
    { key: "service", label: "PDS-server", type: "url", placeholder: "https://bsky.social", optional: true },
  ],
  setupHint: "Bruk et app-passord, ikke ditt vanlige passord.",
  async publish({ caption, media, credentials }) {
    const service = credentials.service || "https://bsky.social";
    const s = await login(service, credentials.handle, credentials.appPassword);
    const auth = { authorization: `Bearer ${s.accessJwt}` };

    let embed: Record<string, unknown> | undefined;
    if (media) {
      if (media.type !== "image") throw new PublishError("Video til Bluesky er ikke støttet ennå i MVP-en");
      const buf = await media.getBuffer();
      if (buf.length > 1_000_000) throw new PublishError("Bluesky tillater maks ~1 MB per bilde");
      const up = await fetchJson<{ blob: unknown }>(`${service}/xrpc/com.atproto.repo.uploadBlob`, {
        method: "POST",
        headers: { ...auth, "content-type": media.mime },
        body: new Uint8Array(buf),
        label: "Bluesky upload",
      });
      embed = { $type: "app.bsky.embed.images", images: [{ alt: "", image: up.blob }] };
    }

    const rec = await fetchJson<{ uri: string }>(`${service}/xrpc/com.atproto.repo.createRecord`, {
      method: "POST",
      headers: { ...auth, "content-type": "application/json" },
      body: JSON.stringify({
        repo: s.did,
        collection: "app.bsky.feed.post",
        record: { $type: "app.bsky.feed.post", text: caption, createdAt: new Date().toISOString(), ...(embed && { embed }) },
      }),
      label: "Bluesky",
    });
    const rkey = rec.uri.split("/").pop();
    return { externalId: rec.uri, externalUrl: `https://bsky.app/profile/${s.handle}/post/${rkey}` };
  },
  async verify(c) {
    try {
      const s = await login(c.service || "https://bsky.social", c.handle, c.appPassword);
      return { ok: true, message: `Logget inn som @${s.handle}` };
    } catch (e) {
      return { ok: false, message: (e as Error).message };
    }
  },
};
