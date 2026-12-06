"use server";

import bcrypt from "bcryptjs";
import { z } from "zod";
import { revalidatePath } from "next/cache";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { getPlatform } from "@/lib/platforms";
import { encryptJson } from "@/lib/crypto";
import { rateLimit, clientIp } from "@/lib/rate-limit";
import { sendVerificationEmail } from "@/lib/account-emails";

export type ActionState = { error?: string; ok?: string } | undefined;

const registerSchema = z.object({
  name: z.string().trim().max(80).optional(),
  email: z.string().trim().toLowerCase().email("Invalid email"),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

export async function registerUser(_prev: ActionState, form: FormData): Promise<ActionState> {
  // ALLOW_SIGNUP: "on" (anyone), "off" (nobody), "first" (only until the first account exists)
  const signup = process.env.ALLOW_SIGNUP ?? "on";
  if (signup === "off" || (signup === "first" && (await db.user.count()) > 0)) return { error: "Sign-ups are closed" };
  const parsed = registerSchema.safeParse(Object.fromEntries(form));
  if (!parsed.success) return { error: parsed.error.issues[0]?.message };
  if (!(await rateLimit(`signup:ip:${await clientIp()}`, 5, 3600))) return { error: "Too many sign-ups from your network. Try again in an hour." };
  const { email, password, name } = parsed.data;
  if (await db.user.findUnique({ where: { email } })) return { error: "That email is already registered" };
  const user = await db.user.create({ data: { email, name: name || null, passwordHash: await bcrypt.hash(password, 12) } });
  await sendVerificationEmail(user).catch((e) => console.error("[signup] verification email failed", e));
  return { ok: "Account created" };
}

export async function connectAccount(_prev: ActionState, form: FormData): Promise<ActionState> {
  const user = await requireUser();
  const def = getPlatform(String(form.get("platform")));
  if (!def || def.auth !== "credentials") return { error: "Unknown platform" };

  const credentials: Record<string, string> = {};
  for (const f of def.credentialFields ?? []) {
    const v = String(form.get(f.key) ?? "").trim();
    if (!v && !f.optional) return { error: `${f.label} is required` };
    if (v) credentials[f.key] = v;
  }

  let message = "Connected";
  if (def.verify) {
    const r = await def.verify(credentials);
    if (!r.ok) return { error: `Could not verify: ${r.message}` };
    message = r.message ?? message;
  }

  const label = String(form.get("label") || def.name);
  await db.platformAccount.upsert({
    where: { userId_platform: { userId: user.id, platform: def.id } },
    create: { userId: user.id, platform: def.id, label, credentials: encryptJson(credentials) },
    update: { label, credentials: encryptJson(credentials) },
  });
  revalidatePath("/accounts");
  return { ok: message };
}

export async function disconnectAccount(form: FormData) {
  const user = await requireUser();
  await db.platformAccount.deleteMany({ where: { userId: user.id, platform: String(form.get("platform")) } });
  revalidatePath("/accounts");
}
