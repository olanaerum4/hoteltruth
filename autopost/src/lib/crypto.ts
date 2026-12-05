import { createCipheriv, createDecipheriv, createHash, randomBytes } from "node:crypto";

/** AES-256-GCM for secrets at rest (connected-account tokens). Format: v1:<iv>:<tag>:<data> (base64url). */
function key() {
  const secret = process.env.ENCRYPTION_KEY || process.env.NEXTAUTH_SECRET;
  if (!secret) throw new Error("ENCRYPTION_KEY eller NEXTAUTH_SECRET må være satt");
  return createHash("sha256").update(secret).digest();
}

export function encrypt(plain: string): string {
  const iv = randomBytes(12);
  const c = createCipheriv("aes-256-gcm", key(), iv);
  const data = Buffer.concat([c.update(plain, "utf8"), c.final()]);
  return ["v1", iv.toString("base64url"), c.getAuthTag().toString("base64url"), data.toString("base64url")].join(":");
}

export function decrypt(value: string): string {
  if (!value.startsWith("v1:")) return value; // legacy plaintext
  const [, iv, tag, data] = value.split(":");
  const d = createDecipheriv("aes-256-gcm", key(), Buffer.from(iv, "base64url"));
  d.setAuthTag(Buffer.from(tag, "base64url"));
  return Buffer.concat([d.update(Buffer.from(data, "base64url")), d.final()]).toString("utf8");
}

export function encryptJson(obj: unknown) {
  return encrypt(JSON.stringify(obj));
}

export function decryptJson<T = Record<string, string>>(value: string): T {
  return JSON.parse(decrypt(value)) as T;
}
