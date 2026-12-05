import type { PlatformDefinition } from "./types";
import { blobFrom, fetchJson } from "./http";

/** Discord via channel webhook — zero OAuth, works instantly. */
export const discord: PlatformDefinition = {
  id: "discord",
  name: "Discord",
  color: "bg-indigo-500 text-white",
  auth: "credentials",
  maxCaptionLength: 2000,
  supports: { text: true, image: true, video: true },
  credentialFields: [
    {
      key: "webhookUrl",
      label: "Webhook URL",
      type: "url",
      placeholder: "https://discord.com/api/webhooks/...",
      help: "Channel settings → Integrations → Webhooks → New webhook → Copy URL",
    },
  ],
  setupHint: "The quickest one: create a webhook in a channel and paste its URL.",
  async publish({ caption, media, credentials }) {
    const url = `${credentials.webhookUrl}${credentials.webhookUrl.includes("?") ? "&" : "?"}wait=true`;
    const form = new FormData();
    form.append("payload_json", JSON.stringify({ content: caption }));
    if (media) form.append("files[0]", blobFrom(await media.getBuffer(), media.mime), media.filename);
    const msg = await fetchJson<{ id: string; channel_id: string; guild_id?: string }>(url, {
      method: "POST",
      body: form,
      label: "Discord",
    });
    return {
      externalId: msg.id,
      externalUrl: msg.guild_id ? `https://discord.com/channels/${msg.guild_id}/${msg.channel_id}/${msg.id}` : undefined,
    };
  },
  async verify(c) {
    try {
      const r = await fetchJson<{ name: string }>(c.webhookUrl, { label: "Discord" });
      return { ok: true, message: `Found webhook “${r.name}”` };
    } catch (e) {
      return { ok: false, message: (e as Error).message };
    }
  },
};
