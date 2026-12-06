"use client";

import { useActionState, useState } from "react";
import { Loader2 } from "lucide-react";
import { changePassword, deleteAccount, resendVerification, updateProfile } from "@/app/account-actions";
import type { ActionState } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

function Feedback({ state }: { state: ActionState }) {
  if (state?.error) return <p className="text-sm text-rose-700">{state.error}</p>;
  if (state?.ok) return <p className="text-sm text-emerald-700">{state.ok}</p>;
  return null;
}

export function ProfileForm({ name }: { name: string }) {
  const [state, action, pending] = useActionState(updateProfile, undefined);
  return (
    <form action={action} className="flex flex-col gap-4">
      <div className="grid max-w-sm gap-2">
        <Label htmlFor="name">Name</Label>
        <Input id="name" name="name" defaultValue={name} maxLength={80} autoComplete="name" />
      </div>
      <div className="flex items-center gap-3">
        <Button type="submit" variant="outline" disabled={pending}>
          {pending && <Loader2 className="animate-spin" />} Save
        </Button>
        <Feedback state={state} />
      </div>
    </form>
  );
}

export function PasswordForm() {
  const [state, action, pending] = useActionState(changePassword, undefined);
  return (
    <form action={action} className="flex flex-col gap-4">
      <div className="grid max-w-sm gap-2">
        <Label htmlFor="current">Current password</Label>
        <Input id="current" name="current" type="password" required autoComplete="current-password" />
      </div>
      <div className="grid max-w-sm gap-2">
        <Label htmlFor="password">New password</Label>
        <Input id="password" name="password" type="password" required minLength={8} autoComplete="new-password" placeholder="At least 8 characters" />
      </div>
      <div className="flex items-center gap-3">
        <Button type="submit" variant="outline" disabled={pending}>
          {pending && <Loader2 className="animate-spin" />} Change password
        </Button>
        <Feedback state={state} />
      </div>
      <p className="text-muted-foreground text-xs">You&apos;ll be signed out on all devices afterwards.</p>
    </form>
  );
}

export function ResendVerification() {
  const [state, action, pending] = useActionState(async () => resendVerification(), undefined);
  return (
    <form action={action} className="flex items-center gap-3">
      <Button type="submit" size="sm" variant="outline" disabled={pending} className="bg-white">
        {pending && <Loader2 className="animate-spin" />} Resend email
      </Button>
      <Feedback state={state} />
    </form>
  );
}

export function DeleteAccountForm({ email }: { email: string }) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [state, action, pending] = useActionState(deleteAccount, undefined);
  if (!open)
    return (
      <Button variant="outline" className="w-fit border-rose-200 text-rose-700 hover:bg-rose-50 hover:text-rose-800" onClick={() => setOpen(true)}>
        Delete my account
      </Button>
    );
  return (
    <form action={action} className="flex max-w-md flex-col gap-3 rounded-xl border border-rose-200 bg-rose-50/50 p-4">
      <p className="text-sm">
        This permanently deletes your account, every post and uploaded file, and the access tokens for your connected
        platforms. Posts already published on TikTok, Instagram etc. stay there. <strong>This can&apos;t be undone.</strong>
      </p>
      <div className="grid gap-2">
        <Label htmlFor="confirm">
          Type <span className="font-mono">{email}</span> to confirm
        </Label>
        <Input id="confirm" name="confirm" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" className="bg-white" />
      </div>
      <Feedback state={state} />
      <div className="flex gap-2">
        <Button type="submit" variant="destructive" disabled={pending || typed.trim().toLowerCase() !== email}>
          {pending && <Loader2 className="animate-spin" />} Delete everything
        </Button>
        <Button type="button" variant="ghost" onClick={() => { setOpen(false); setTyped(""); }}>Cancel</Button>
      </div>
    </form>
  );
}
