import { NextResponse } from "next/server";
import { cookies } from "next/headers";
import { getUserId } from "@/lib/auth";
import { getPlatform } from "@/lib/platforms";
import { buildAuthorizeUrl, isOAuthConfigured } from "@/lib/oauth";
import { encryptJson } from "@/lib/crypto";
import { appUrl } from "@/lib/media-url";

export async function GET(_req: Request, { params }: { params: Promise<{ platform: string }> }) {
  const { platform } = await params;
  const userId = await getUserId();
  if (!userId) return NextResponse.redirect(`${appUrl()}/login`);
  const def = getPlatform(platform);
  if (!def?.oauth || !isOAuthConfigured(def))
    return NextResponse.redirect(`${appUrl()}/accounts?error=${encodeURIComponent(`${def?.name ?? platform} er ikke konfigurert`)}`);

  const { url, state, verifier } = buildAuthorizeUrl(def);
  (await cookies()).set(`oauth_${def.id}`, encryptJson({ state, verifier, userId }), {
    httpOnly: true,
    secure: appUrl().startsWith("https"),
    sameSite: "lax",
    path: "/api/oauth",
    maxAge: 600,
  });
  return NextResponse.redirect(url);
}
