"use client";

import { useActionState } from "react";
import Link from "next/link";
import { CheckCircle2, Loader2, MailCheck, RefreshCw } from "lucide-react";
import { registerUser, type ActionState } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type State = (NonNullable<ActionState> & { email?: string; stale?: boolean }) | undefined;

export default function RegisterPage() {
  const [state, action, pending] = useActionState<State, FormData>(async (prev, form) => {
    try {
      const res = await registerUser(prev, form);
      return { ...res, email: String(form.get("email") ?? "").trim() };
    } catch {
      // Typically a form loaded before a new version of the app went live.
      return { error: "Postkite was just updated, so this form is out of date. Reload the page and try again.", stale: true };
    }
  }, undefined);

  if (state?.ok) {
    return (
      <div className="flex flex-col gap-8">
        <div className="flex size-14 items-center justify-center rounded-full bg-emerald-50 text-emerald-600 ring-1 ring-emerald-100">
          <CheckCircle2 className="size-7" />
        </div>
        <div>
          <h1 className="text-3xl font-bold">Account created</h1>
          <p className="text-muted-foreground mt-2">You&apos;re all set. Sign in to schedule your first post.</p>
        </div>
        {state.email && (
          <p className="flex gap-3 rounded-lg border bg-white p-4 text-sm">
            <MailCheck className="mt-0.5 size-5 shrink-0 text-slate-500" />
            <span>
              We&apos;ve sent a confirmation link to <strong>{state.email}</strong>. Open it when you have a moment – you don&apos;t
              need to wait to sign in.
            </span>
          </p>
        )}
        <Button asChild size="lg" className="h-11">
          <Link href="/login?registered=1">Sign in</Link>
        </Button>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-3xl font-bold">Create your account</h1>
        <p className="text-muted-foreground mt-2">Get your first post scheduled in under a minute.</p>
      </div>
      <form action={action} className="flex flex-col gap-4">
        <div className="grid gap-2">
          <Label htmlFor="name">Name</Label>
          <Input id="name" name="name" autoComplete="name" placeholder="Your name" className="h-11" />
        </div>
        <div className="grid gap-2">
          <Label htmlFor="email">Email</Label>
          <Input id="email" name="email" type="email" required autoComplete="email" placeholder="you@example.com" className="h-11" />
        </div>
        <div className="grid gap-2">
          <Label htmlFor="password">Password</Label>
          <Input id="password" name="password" type="password" required minLength={8} autoComplete="new-password" placeholder="At least 8 characters" className="h-11" />
        </div>
        {state?.error && (
          <div className="flex flex-col items-start gap-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">
            <p>{state.error}</p>
            {state.stale && (
              <Button type="button" size="sm" variant="outline" className="bg-white" onClick={() => window.location.reload()}>
                <RefreshCw /> Reload page
              </Button>
            )}
          </div>
        )}
        <Button type="submit" disabled={pending} size="lg" className="h-11">
          {pending && <Loader2 className="animate-spin" />} Create account
        </Button>
        <p className="text-muted-foreground text-xs">
          By creating an account you agree to the{" "}
          <Link href="/terms" className="underline underline-offset-2">Terms</Link> and{" "}
          <Link href="/privacy" className="underline underline-offset-2">Privacy Policy</Link>.
        </p>
      </form>
      <p className="text-muted-foreground text-sm">
        Already have an account?{" "}
        <Link href="/login" className="text-primary font-medium hover:underline">Sign in</Link>
      </p>
    </div>
  );
}
