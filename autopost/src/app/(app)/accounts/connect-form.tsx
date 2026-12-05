"use client";

import { useActionState, useState } from "react";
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
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        Koble til
      </Button>
    );

  return (
    <form action={action} className="flex flex-col gap-3">
      <input type="hidden" name="platform" value={platform.id} />
      <div className="grid gap-1.5">
        <Label htmlFor={`${platform.id}-label`}>Navn på kontoen</Label>
        <Input id={`${platform.id}-label`} name="label" placeholder={`Min ${platform.name}`} />
      </div>
      {(platform.credentialFields ?? []).map((f) => (
        <div key={f.key} className="grid gap-1.5">
          <Label htmlFor={`${platform.id}-${f.key}`}>
            {f.label} {f.optional && <span className="text-muted-foreground font-normal">(valgfritt)</span>}
          </Label>
          <Input
            id={`${platform.id}-${f.key}`}
            name={f.key}
            type={f.type ?? "text"}
            placeholder={f.placeholder}
            required={!f.optional}
            autoComplete="off"
          />
          {f.help && <p className="text-muted-foreground text-xs">{f.help}</p>}
        </div>
      ))}
      {state?.error && <p className="text-destructive text-sm">{state.error}</p>}
      {state?.ok && <p className="text-sm text-emerald-600">{state.ok}</p>}
      <div className="flex gap-2">
        <Button size="sm" type="submit" disabled={pending}>{pending ? "Verifiserer…" : "Lagre"}</Button>
        <Button size="sm" type="button" variant="ghost" onClick={() => setOpen(false)}>Avbryt</Button>
      </div>
    </form>
  );
}
