import { createHash, randomBytes } from "node:crypto";
import { db } from "@/lib/db";

export type TokenType = "verify" | "reset";
const sha256 = (s: string) => createHash("sha256").update(s).digest("hex");

/** Creates a one-time token (only its hash is stored) and invalidates older ones of the same type. */
export async function createToken(userId: string, type: TokenType, ttlMs: number) {
  const raw = randomBytes(32).toString("base64url");
  await db.$transaction([
    db.authToken.deleteMany({ where: { userId, type } }),
    db.authToken.create({ data: { userId, type, tokenHash: sha256(raw), expiresAt: new Date(Date.now() + ttlMs) } }),
  ]);
  return raw;
}

/** Atomically marks a token as used. Returns the userId, or null if invalid/expired/used. */
export async function consumeToken(raw: string, type: TokenType) {
  if (!raw || raw.length > 100) return null;
  const tokenHash = sha256(raw);
  const res = await db.authToken.updateMany({
    where: { tokenHash, type, usedAt: null, expiresAt: { gt: new Date() } },
    data: { usedAt: new Date() },
  });
  if (res.count !== 1) return null;
  const t = await db.authToken.findUnique({ where: { tokenHash }, select: { userId: true } });
  return t?.userId ?? null;
}

/** Checks a token without consuming it (to render the reset form). */
export async function peekToken(raw: string, type: TokenType) {
  if (!raw || raw.length > 100) return false;
  const t = await db.authToken.findUnique({ where: { tokenHash: sha256(raw) } });
  return !!t && t.type === type && !t.usedAt && t.expiresAt > new Date();
}
