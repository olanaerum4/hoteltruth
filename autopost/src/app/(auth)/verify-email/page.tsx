import Link from "next/link";
import type { Metadata } from "next";
import { CheckCircle2, XCircle } from "lucide-react";
import { db } from "@/lib/db";
import { consumeToken } from "@/lib/tokens";

export const metadata: Metadata = { title: "Confirm email" };

export default async function VerifyEmailPage({ searchParams }: PageProps<"/verify-email">) {
  const { token } = await searchParams;
  const userId = await consumeToken(typeof token === "string" ? token : "", "verify");
  if (userId) await db.user.update({ where: { id: userId }, data: { emailVerifiedAt: new Date() } });

  return (
    <div className="flex flex-col gap-6">
      {userId ? <CheckCircle2 className="size-10 text-emerald-600" /> : <XCircle className="size-10 text-rose-500" />}
      <div>
        <h1 className="text-3xl font-bold">{userId ? "Email confirmed" : "That link didn't work"}</h1>
        <p className="text-muted-foreground mt-2">
          {userId
            ? "Thanks! Your account is all set."
            : "It may have expired or already been used. Sign in and use “Resend email” on your dashboard to get a new one."}
        </p>
      </div>
      <Link href="/dashboard" className="text-primary text-sm font-medium hover:underline">Go to your dashboard →</Link>
    </div>
  );
}
