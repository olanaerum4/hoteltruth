import { Zap, CheckCircle2, LogIn, AlertTriangle, KeyRound } from "lucide-react";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { platforms, platformInfo, type PlatformDefinition } from "@/lib/platforms";
import { redirectUri } from "@/lib/oauth";
import { disconnectAccount } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/page-header";
import { PlatformIcon } from "@/components/platform-badge";
import { ConnectForm } from "./connect-form";

export const metadata = { title: "Accounts" };

export default async function AccountsPage({ searchParams }: PageProps<"/accounts">) {
  const user = await requireUser();
  const { error, connected } = await searchParams;
  const accounts = await db.platformAccount.findMany({ where: { userId: user.id } });
  const demo = process.env.DEMO_MODE !== "off";

  const renderCard = (p: PlatformDefinition) => {
    const acc = accounts.find((a) => a.platform === p.id);
    const info = platformInfo(p);
    return (
      <div key={p.id} className="shadow-soft flex flex-col gap-4 rounded-2xl border bg-white p-5">
        <div className="flex items-start gap-3">
          <PlatformIcon id={p.id} className="size-11 rounded-xl text-base" />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="font-semibold">{p.name}</h3>
              {acc ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                  <Zap className="size-3" /> Live
                </span>
              ) : p.auth === "oauth" && !info.oauthReady ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700">
                  <KeyRound className="size-3" /> Needs app keys
                </span>
              ) : null}
            </div>
            {p.setupHint && <p className="text-muted-foreground mt-1 text-sm">{p.setupHint}</p>}
          </div>
        </div>
        {acc ? (
          <div className="flex items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2">
            <span className="flex min-w-0 items-center gap-2 text-sm font-medium">
              <CheckCircle2 className="size-4 shrink-0 text-emerald-500" /> <span className="truncate">{acc.label}</span>
            </span>
            <form action={disconnectAccount}>
              <input type="hidden" name="platform" value={p.id} />
              <Button size="sm" variant="ghost" className="text-muted-foreground hover:text-rose-600">Disconnect</Button>
            </form>
          </div>
        ) : p.auth === "oauth" ? (
          info.oauthReady ? (
            <Button asChild className="w-fit rounded-full">
              {/* Full navigation (not client-side) so the OAuth redirect happens */}
              <a href={`/api/oauth/${p.id}/start`}><LogIn /> Connect with {p.name}</a>
            </Button>
          ) : (
            <div className="text-muted-foreground space-y-1.5 rounded-xl bg-slate-50 p-3 text-xs">
              <p>
                Set <code className="rounded bg-white px-1 py-0.5 ring-1 ring-slate-200">{info.oauthEnv?.[0]}</code> and{" "}
                <code className="rounded bg-white px-1 py-0.5 ring-1 ring-slate-200">{info.oauthEnv?.[1]}</code> on the server.
              </p>
              <p className="break-all">
                Redirect URI: <code className="rounded bg-white px-1 py-0.5 ring-1 ring-slate-200">{redirectUri(p.id)}</code>
              </p>
            </div>
          )
        ) : (
          <ConnectForm platform={info} />
        )}
      </div>
    );
  };

  return (
    <div>
      <PageHeader
        title="Accounts"
        description={
          demo
            ? "Connect where you want to publish. Platforms without an account run in demo mode, so you can try everything first."
            : "Connect the accounts you want to publish to."
        }
      />
      {typeof error === "string" && (
        <p className="mb-6 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          <AlertTriangle className="size-4 shrink-0" /> {error}
        </p>
      )}
      {typeof connected === "string" && (
        <p className="mb-6 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
          <CheckCircle2 className="size-4" /> Connected! Your posts can now go live there.
        </p>
      )}
      <section className="mb-10">
        <h2 className="mb-4 text-lg font-semibold">Social networks</h2>
        <div className="grid gap-4 md:grid-cols-2">{platforms.filter((p) => p.auth === "oauth").map(renderCard)}</div>
      </section>
      <section>
        <h2 className="mb-4 text-lg font-semibold">Communities & channels</h2>
        <div className="grid gap-4 md:grid-cols-2">{platforms.filter((p) => p.auth === "credentials").map(renderCard)}</div>
      </section>
    </div>
  );
}
