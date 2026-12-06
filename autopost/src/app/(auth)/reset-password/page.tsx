import Link from "next/link";
import type { Metadata } from "next";
import { peekToken } from "@/lib/tokens";
import { ResetForm } from "./reset-form";

export const metadata: Metadata = { title: "Choose a new password" };

export default async function ResetPasswordPage({ searchParams }: PageProps<"/reset-password">) {
  const { token } = await searchParams;
  const t = typeof token === "string" ? token : "";
  const valid = await peekToken(t, "reset");
  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-3xl font-bold">{valid ? "Choose a new password" : "This link has expired"}</h1>
        <p className="text-muted-foreground mt-2">
          {valid
            ? "You'll be signed out on all devices and can sign in with the new password right after."
            : "Reset links work once and only for an hour. Request a fresh one – it takes a few seconds."}
        </p>
      </div>
      {valid ? (
        <ResetForm token={t} />
      ) : (
        <Link href="/forgot-password" className="text-primary text-sm font-medium hover:underline">Send me a new link →</Link>
      )}
    </div>
  );
}
