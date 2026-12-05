"use client";

import { useActionState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { registerUser } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function RegisterPage() {
  const router = useRouter();
  const [state, action, pending] = useActionState(registerUser, undefined);

  useEffect(() => {
    if (state?.ok) router.push("/login?registered=1");
  }, [state, router]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Opprett konto</CardTitle>
        <CardDescription>Kom i gang på under ett minutt.</CardDescription>
      </CardHeader>
      <CardContent>
        <form action={action} className="flex flex-col gap-4">
          <div className="grid gap-2">
            <Label htmlFor="name">Navn</Label>
            <Input id="name" name="name" autoComplete="name" />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="email">E-post</Label>
            <Input id="email" name="email" type="email" required autoComplete="email" />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="password">Passord</Label>
            <Input id="password" name="password" type="password" required minLength={8} autoComplete="new-password" />
          </div>
          {state?.error && <p className="text-destructive text-sm">{state.error}</p>}
          <Button type="submit" disabled={pending}>{pending ? "Oppretter…" : "Opprett konto"}</Button>
          <p className="text-muted-foreground text-center text-sm">
            Har du konto? <Link href="/login" className="text-foreground underline">Logg inn</Link>
          </p>
        </form>
      </CardContent>
    </Card>
  );
}
