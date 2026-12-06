import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { getUserId } from "@/lib/auth";
import { decryptJson, encryptJson } from "@/lib/crypto";
import { refreshIfNeeded } from "@/lib/oauth";
import { getPlatform } from "@/lib/platforms";
import { queryCreatorInfo } from "@/lib/platforms/tiktok";
import type { TikTokCreatorInfo } from "@/lib/platforms/tiktok-options";

export const dynamic = "force-dynamic";

/** TikTok requires the composer to show the creator's nickname and allowed options before every post. */
export async function GET() {
  const userId = await getUserId();
  if (!userId) return NextResponse.json({ error: "Not signed in" }, { status: 401 });
  const account = await db.platformAccount.findFirst({ where: { userId, platform: "tiktok" } });
  if (!account) return NextResponse.json({ connected: false } satisfies TikTokCreatorInfo);
  try {
    const def = getPlatform("tiktok")!;
    const { creds, changed } = await refreshIfNeeded(def, decryptJson(account.credentials));
    if (changed) await db.platformAccount.update({ where: { id: account.id }, data: { credentials: encryptJson(creds) } });
    return NextResponse.json(await queryCreatorInfo(creds.accessToken));
  } catch (e) {
    return NextResponse.json({ error: e instanceof Error ? e.message : "Could not load TikTok account info" }, { status: 502 });
  }
}
