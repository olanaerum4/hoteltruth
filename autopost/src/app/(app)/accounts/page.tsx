import { Zap, FlaskConical, CheckCircle2 } from "lucide-react";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { platforms, platformInfo } from "@/lib/platforms";
import { disconnectAccount } from "@/app/actions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConnectForm } from "./connect-form";

export default async function AccountsPage() {
  const user = await requireUser();
  const accounts = await db.platformAccount.findMany({ where: { userId: user.id } });
  const live = platforms.filter((p) => p.integration === "live");
  const simulated = platforms.filter((p) => p.integration === "simulated");

  const renderCard = (p: (typeof platforms)[number]) => {
    const acc = accounts.find((a) => a.platform === p.id);
    return (
      <Card key={p.id} className="gap-4">
        <CardHeader>
          <div className="flex items-center justify-between gap-2">
            <CardTitle>
              <span className={`rounded-full px-2.5 py-1 text-sm ${p.color}`}>{p.name}</span>
            </CardTitle>
            {p.integration === "live" ? (
              <Badge variant="success"><Zap /> Live-integrasjon</Badge>
            ) : (
              <Badge variant="secondary"><FlaskConical /> Simulert</Badge>
            )}
          </div>
          {p.setupHint && <CardDescription>{p.setupHint}</CardDescription>}
        </CardHeader>
        <CardContent>
          {acc ? (
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2 text-sm">
                <CheckCircle2 className="size-4 text-emerald-600" /> Koblet: {acc.label}
              </span>
              <form action={disconnectAccount}>
                <input type="hidden" name="platform" value={p.id} />
                <Button size="sm" variant="ghost">Koble fra</Button>
              </form>
            </div>
          ) : (
            <ConnectForm platform={platformInfo(p)} />
          )}
        </CardContent>
      </Card>
    );
  };

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl font-semibold">Kontoer</h1>
        <p className="text-muted-foreground text-sm">
          Plattformer uten koblet konto publiseres i demo-modus (simulert), så du kan teste hele flyten med en gang.
        </p>
      </div>
      <section className="flex flex-col gap-3">
        <h2 className="font-medium">Klare for ekte posting</h2>
        <div className="grid gap-4 md:grid-cols-2">{live.map(renderCard)}</div>
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="font-medium">Kommer – simulert inntil videre</h2>
        <div className="grid gap-4 md:grid-cols-2">{simulated.map(renderCard)}</div>
      </section>
    </div>
  );
}
