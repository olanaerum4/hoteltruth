"use client";

import { useActionState } from "react";
import Link from "next/link";
import { Loader2, MailCheck } from "lucide-react";
import { requestPasswordReset } from "@/app/account-actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function ForgotPasswordPage() {
  const [state, action, pending] = useActionState(requestPasswordReset, undefined);
  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-3xl font-bold">Forgot your password?</h1>
        <p className="text-muted-foreground mt-2">Enter the email you signed up with and we&apos;ll send you a link to choose a new one.</p>
      </div>
      {state?.ok ? (
        <p className="flex gap-3 rounded-lg border bg-white p-4 text-sm">
          <MailCheck className="size-5 shrink-0 text-emerald-600" /> {state.ok}
        </p>
      ) : (
        <form action={action} className="flex flex-col gap-4">
          <div className="grid gap-2">
            <Label htmlFor="email">Email</Label>
            <Input id="email" name="email" type="email" required autoComplete="email" placeholder="you@example.com" className="h-11" />
          </div>
          {state?.error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{state.error}</p>}
          <Button type="submit" disabled={pending} size="lg" className="h-11">
            {pending && <Loader2 className="animate-spin" />} Send reset link
          </Button>
        </form>
      )}
      <p className="text-muted-foreground text-sm">
        Remembered it? <Link href="/login" className="text-primary font-medium hover:underline">Back to sign in</Link>
      </p>
    </div>
  );
}
