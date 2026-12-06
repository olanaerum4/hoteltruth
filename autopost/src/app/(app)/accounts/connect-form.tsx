"use client";

import { useActionState, useState } from "react";
import { Loader2, Plus } from "lucide-react";
import { connectAccount } from "@/app/actions";
import type { PlatformInfo } from "@/lib/platforms";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function ConnectForm({ platform }: { platform: PlatformInfo }) {
  const [open, setOpen] = useState(false);
  const [state, action, pending] = useActionState(connectAccount, undefined);

  if (!open)
    return (
      <Button variant="outline" className="w-fit rounded-full" onClick={() => setOpen(true)}>
        <Plus /> Connect
      </Button>
    );

  return (
    <form action={action} className="flex flex-col gap-3 rounded-xl bg-slate-50 p-4">
      <input type="hidden" name="platform" value={platform.id} />
      <div className="grid gap-1.5">
        <Label htmlFor={`${platform.id}-label`}>Account name</Label>
        <Input id={`${platform.id}-label`} name="label" placeholder={`My ${platform.name}`} className="bg-white" />
      </div>
      {(platform.credentialFields ?? []).map((f) => (
        <div key={f.key} className="grid gap-1.5">
          <Label htmlFor={`${platform.id}-${f.key}`}>
            {f.label} {f.optional && <span className="text-muted-foreground font-normal">(optional)</span>}
          </Label>
          <Input
            id={`${platform.id}-${f.key}`}
            name={f.key}
            type={f.type ?? "text"}
            placeholder={f.placeholder}
            required={!f.optional}
            autoComplete="off"
            className="bg-white"
          />
          {f.help && <p className="text-muted-foreground text-xs">{f.help}</p>}
        </div>
      ))}
      {state?.error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{state.error}</p>}
      {state?.ok && <p className="text-sm text-emerald-700">{state.ok}</p>}
      <div className="flex gap-2">
        <Button size="sm" type="submit" disabled={pending} className="rounded-full">
          {pending && <Loader2 className="animate-spin" />} {pending ? "Verifying…" : "Save & verify"}
        </Button>
        <Button size="sm" type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </form>
  );
}
