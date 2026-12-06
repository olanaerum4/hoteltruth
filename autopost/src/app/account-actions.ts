"use server";

import bcrypt from "bcryptjs";
import { z } from "zod";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { consumeToken } from "@/lib/tokens";
import { rateLimit, clientIp, pruneRateLimits } from "@/lib/rate-limit";
import { sendPasswordResetEmail, sendVerificationEmail } from "@/lib/account-emails";
import { deleteMedia } from "@/lib/storage";
import type { ActionState } from "@/app/actions";

const password = z.string().min(8, "Password must be at least 8 characters").max(200);

export async function requestPasswordReset(_prev: ActionState, form: FormData): Promise<ActionState> {
  const email = String(form.get("email") ?? "").trim().toLowerCase();
  if (!z.string().email().safeParse(email).success) return { error: "Enter a valid email address" };
  const ip = await clientIp();
  if (!(await rateLimit(`reset:ip:${ip}`, 10, 3600)) || !(await rateLimit(`reset:email:${email}`, 3, 3600))) {
    return { error: "Too many requests. Try again in an hour." };
  }
  const user = await db.user.findUnique({ where: { email } });
  if (user) await sendPasswordResetEmail(user).catch((e) => console.error("[reset] email failed", e));
  if (Math.random() < 0.05) await pruneRateLimits().catch(() => {});
  // Same answer whether or not the account exists, so emails can't be probed.
  return { ok: "If there's an account for that email, a reset link is on its way. Check your inbox (and spam)." };
}

export async function resetPassword(_prev: ActionState, form: FormData): Promise<ActionState> {
  const parsed = password.safeParse(form.get("password"));
  if (!parsed.success) return { error: parsed.error.issues[0]?.message };
  if (form.get("password") !== form.get("confirm")) return { error: "The passwords don't match" };
  const userId = await consumeToken(String(form.get("token") ?? ""), "reset");
  if (!userId) return { error: "This link has expired or was already used. Request a new one." };
  await db.user.update({
    where: { id: userId },
    data: {
      passwordHash: await bcrypt.hash(parsed.data, 12),
      sessionVersion: { increment: 1 }, // sign out everywhere
      emailVerifiedAt: new Date(), // they proved access to the inbox
    },
  });
  redirect("/login?notice=reset");
}

export async function resendVerification(): Promise<ActionState> {
  const u = await requireUser();
  const user = await db.user.findUnique({ where: { id: u.id } });
  if (!user || user.emailVerifiedAt) return { ok: "Your email is already confirmed." };
  if (!(await rateLimit(`verify:user:${user.id}`, 3, 3600))) return { error: "We've sent a few already – check your spam folder, or try again in an hour." };
  const r = await sendVerificationEmail(user);
  return r.ok ? { ok: `Sent! Check ${user.email}.` } : { error: "We couldn't send the email right now. Try again later." };
}

export async function updateProfile(_prev: ActionState, form: FormData): Promise<ActionState> {
  const u = await requireUser();
  const name = String(form.get("name") ?? "").trim().slice(0, 80);
  await db.user.update({ where: { id: u.id }, data: { name: name || null } });
  revalidatePath("/", "layout");
  return { ok: "Saved" };
}

export async function changePassword(_prev: ActionState, form: FormData): Promise<ActionState> {
  const u = await requireUser();
  const user = await db.user.findUnique({ where: { id: u.id } });
  if (!user) redirect("/login");
  if (!(await rateLimit(`pwchange:user:${user.id}`, 10, 3600))) return { error: "Too many attempts. Try again later." };
  if (!(await bcrypt.compare(String(form.get("current") ?? ""), user.passwordHash))) return { error: "Your current password is wrong" };
  const parsed = password.safeParse(form.get("password"));
  if (!parsed.success) return { error: parsed.error.issues[0]?.message };
  // Bumping sessionVersion signs out every device, including this one.
  await db.user.update({ where: { id: user.id }, data: { passwordHash: await bcrypt.hash(parsed.data, 12), sessionVersion: { increment: 1 } } });
  redirect("/login?notice=password");
}

export async function deleteAccount(_prev: ActionState, form: FormData): Promise<ActionState> {
  const u = await requireUser();
  const user = await db.user.findUnique({ where: { id: u.id } });
  if (!user) redirect("/");
  if (String(form.get("confirm") ?? "").trim().toLowerCase() !== user.email) return { error: "Type your email address exactly to confirm" };

  const media = await db.post.findMany({ where: { userId: user.id, mediaPath: { not: null } }, select: { mediaPath: true } });
  for (const m of media) await deleteMedia(m.mediaPath!).catch((e) => console.error("[delete-account] media", e));
  // Cascades to posts, delivery targets, connected accounts (incl. encrypted tokens) and auth tokens.
  await db.user.delete({ where: { id: user.id } });
  await db.rateLimit.deleteMany({ where: { key: { contains: user.email } } }).catch(() => {});
  redirect("/?deleted=1");
}
