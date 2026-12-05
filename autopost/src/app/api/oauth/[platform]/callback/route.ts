import { NextResponse } from "next/server";
import { cookies } from "next/headers";
import { db } from "@/lib/db";
import { getUserId } from "@/lib/auth";
import { getPlatform } from "@/lib/platforms";
import { exchangeCode } from "@/lib/oauth";
import { decryptJson, encryptJson } from "@/lib/crypto";
import { appUrl } from "@/lib/media-url";

export const maxDuration = 60;

export async function GET(req: Request, { params }: { params: Promise<{ platform: string }> }) {
  const { platform } = await params;
  const back = (q: string) => NextResponse.redirect(`${appUrl()}/accounts?${q}`);
  const def = getPlatform(platform);
  if (!def?.oauth) return back("error=Ukjent+plattform");

  const url = new URL(req.url);
  const jar = await cookies();
  const raw = jar.get(`oauth_${def.id}`)?.value;
  jar.delete({ name: `oauth_${def.id}`, path: "/api/oauth" });

  const err = url.searchParams.get("error_description") || url.searchParams.get("error");
  if (err) return back(`error=${encodeURIComponent(`${def.name}: ${err}`)}`);

  const userId = await getUserId();
  let saved: { state: string; verifier?: string; userId: string } | null = null;
  try {
    saved = raw ? decryptJson(raw) : null;
  } catch {}
  if (!userId || !saved || saved.userId !== userId || saved.state !== url.searchParams.get("state"))
    return back("error=Ugyldig+eller+utl%C3%B8pt+innlogging+%E2%80%93+pr%C3%B8v+igjen");

  const code = url.searchParams.get("code");
  if (!code) return back("error=Mangler+kode");

  try {
    const tokens = await exchangeCode(def, code, saved.verifier);
    const account = await def.oauth.onConnected(tokens);
    await db.platformAccount.upsert({
      where: { userId_platform: { userId, platform: def.id } },
      create: { userId, platform: def.id, label: account.label, credentials: encryptJson(account.credentials) },
      update: { label: account.label, credentials: encryptJson(account.credentials) },
    });
    return back(`connected=${def.id}`);
  } catch (e) {
    console.error(`[oauth] ${def.id}`, e);
    return back(`error=${encodeURIComponent((e as Error).message.slice(0, 300))}`);
  }
}
