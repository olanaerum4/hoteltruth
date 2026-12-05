import { Zap, CheckCircle2, LogIn, AlertTriangle, KeyRound } from "lucide-react";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { platforms, platformInfo, type PlatformDefinition } from "@/lib/platforms";
import { redirectUri } from "@/lib/oauth";
import { disconnectAccount } from "@/app/actions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConnectForm } from "./connect-form";

export default async function AccountsPage({ searchParams }: PageProps<"/accounts">) {
  const user = await requireUser();
  const { error, connected } = await searchParams;
  const accounts = await db.platformAccount.findMany({ where: { userId: user.id } });
  const demo = process.env.DEMO_MODE !== "off";

  const renderCard = (p: PlatformDefinition) => {
    const acc = accounts.find((a) => a.platform === p.id);
    const info = platformInfo(p);
    return (
      <Card key={p.id} className="gap-4">
        <CardHeader>
          <div className="flex items-center justify-between gap-2">
            <CardTitle>
              <span className={`rounded-full px-2.5 py-1 text-sm ${p.color}`}>{p.name}</span>
            </CardTitle>
            {acc ? (
              <Badge variant="success"><Zap /> Live</Badge>
            ) : p.auth === "oauth" && !info.oauthReady ? (
              <Badge variant="warning"><KeyRound /> Mangler app-nøkler</Badge>
            ) : (
              <Badge variant="secondary">Ikke koblet</Badge>
            )}
          </div>
          {p.setupHint && <CardDescription>{p.setupHint}</CardDescription>}
        </CardHeader>
        <CardContent>
          {acc ? (
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2 text-sm">
                <CheckCircle2 className="size-4 text-emerald-600" /> {acc.label}
              </span>
              <form action={disconnectAccount}>
                <input type="hidden" name="platform" value={p.id} />
                <Button size="sm" variant="ghost">Koble fra</Button>
              </form>
            </div>
          ) : p.auth === "oauth" ? (
            info.oauthReady ? (
              <Button size="sm" asChild>
                {/* Full navigation (not client-side) so the OAuth redirect happens */}
                <a href={`/api/oauth/${p.id}/start`}><LogIn /> Logg inn med {p.name}</a>
              </Button>
            ) : (
              <div className="text-muted-foreground space-y-1 text-xs">
                <p>
                  Sett <code className="bg-muted rounded px-1">{info.oauthEnv?.[0]}</code> og{" "}
                  <code className="bg-muted rounded px-1">{info.oauthEnv?.[1]}</code> på serveren.
                </p>
                <p>
                  Redirect-URI: <code className="bg-muted rounded px-1 break-all">{redirectUri(p.id)}</code>
                </p>
              </div>
            )
          ) : (
            <ConnectForm platform={info} />
          )}
        </CardContent>
      </Card>
    );
  };

  const easy = platforms.filter((p) => p.auth === "credentials");
  const oauth = platforms.filter((p) => p.auth === "oauth");

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl font-semibold">Kontoer</h1>
        <p className="text-muted-foreground text-sm">
          {demo
            ? "Plattformer uten koblet konto kjøres i demo-modus (simulert), så du kan teste flyten uten nøkler."
            : "Koble til kontoene du vil publisere til."}
        </p>
      </div>
      {typeof error === "string" && (
        <p className="border-destructive/30 bg-destructive/10 text-destructive flex items-center gap-2 rounded-lg border p-3 text-sm">
          <AlertTriangle className="size-4 shrink-0" /> {error}
        </p>
      )}
      {typeof connected === "string" && (
        <p className="flex items-center gap-2 rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-800">
          <CheckCircle2 className="size-4" /> Koblet til! Du kan nå publisere ekte poster dit.
        </p>
      )}
      <section className="flex flex-col gap-3">
        <h2 className="font-medium">Sosiale medier (logg inn)</h2>
        <div className="grid gap-4 md:grid-cols-2">{oauth.map(renderCard)}</div>
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="font-medium">Kanaler og fellesskap (lim inn nøkkel)</h2>
        <div className="grid gap-4 md:grid-cols-2">{easy.map(renderCard)}</div>
      </section>
    </div>
  );
}
