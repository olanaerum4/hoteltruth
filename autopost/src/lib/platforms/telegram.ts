import type { PlatformDefinition } from "./types";
import { blobFrom, fetchJson } from "./http";

type TgResponse = { ok: boolean; result: { message_id: number; chat: { username?: string } } };

/** Telegram Bot API — post to a channel/group where the bot is admin. */
export const telegram: PlatformDefinition = {
  id: "telegram",
  name: "Telegram",
  color: "bg-sky-500 text-white",
  auth: "credentials",
  maxCaptionLength: 1024, // caption limit with media (4096 for text-only)
  supports: { text: true, image: true, video: true },
  credentialFields: [
    { key: "botToken", label: "Bot token", type: "password", placeholder: "123456:ABC-DEF...", help: "From @BotFather" },
    { key: "chatId", label: "Chat ID / channel", placeholder: "@mychannel or -100123456789", help: "The bot must be an admin of the channel" },
  ],
  setupHint: "Create a bot with @BotFather and add it as an admin of your channel.",
  async publish({ caption, media, credentials }) {
    const base = `https://api.telegram.org/bot${credentials.botToken}`;
    let res: TgResponse;
    if (!media) {
      res = await fetchJson<TgResponse>(`${base}/sendMessage`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ chat_id: credentials.chatId, text: caption }),
        label: "Telegram",
      });
    } else {
      const form = new FormData();
      form.append("chat_id", credentials.chatId);
      form.append("caption", caption);
      const field = media.type === "video" ? "video" : "photo";
      form.append(field, blobFrom(await media.getBuffer(), media.mime), media.filename);
      res = await fetchJson<TgResponse>(`${base}/${media.type === "video" ? "sendVideo" : "sendPhoto"}`, {
        method: "POST",
        body: form,
        label: "Telegram",
      });
    }
    const username = res.result.chat.username;
    return {
      externalId: String(res.result.message_id),
      externalUrl: username ? `https://t.me/${username}/${res.result.message_id}` : undefined,
    };
  },
  async verify(c) {
    try {
      const r = await fetchJson<{ result: { username: string } }>(`https://api.telegram.org/bot${c.botToken}/getMe`, {
        label: "Telegram",
      });
      return { ok: true, message: `Bot @${r.result.username} OK` };
    } catch (e) {
      return { ok: false, message: (e as Error).message };
    }
  },
};
