import Link from "next/link";
import { PlusCircle, CalendarClock, CheckCircle2, AlertTriangle, Plug } from "lucide-react";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PostCard } from "@/components/post-card";
import { AutoRefresh } from "@/components/auto-refresh";
import { cn } from "@/lib/utils";

const TABS = {
  upcoming: { label: "Planlagt", statuses: ["SCHEDULED", "PUBLISHING"] },
  published: { label: "Publisert", statuses: ["PUBLISHED", "PARTIAL"] },
  failed: { label: "Feilet", statuses: ["FAILED"] },
  drafts: { label: "Utkast", statuses: ["DRAFT"] },
};
type TabKey = keyof typeof TABS;

export default async function DashboardPage({ searchParams }: PageProps<"/dashboard">) {
  const user = await requireUser();
  const { tab: rawTab } = await searchParams;
  const tab: TabKey = typeof rawTab === "string" && rawTab in TABS ? (rawTab as TabKey) : "upcoming";

  const [counts, accounts, posts] = await Promise.all([
    db.post.groupBy({ by: ["status"], where: { userId: user.id }, _count: true }),
    db.platformAccount.count({ where: { userId: user.id } }),
    db.post.findMany({
      where: { userId: user.id, status: { in: TABS[tab].statuses } },
      include: { targets: true },
      orderBy: tab === "upcoming" ? { scheduledAt: "asc" } : { updatedAt: "desc" },
      take: 100,
    }),
  ]);
  const count = (...s: string[]) => counts.filter((c) => s.includes(c.status)).reduce((n, c) => n + c._count, 0);

  const stats = [
    { label: "Planlagt", value: count("SCHEDULED", "PUBLISHING"), icon: CalendarClock, tab: "upcoming" },
    { label: "Publisert", value: count("PUBLISHED", "PARTIAL"), icon: CheckCircle2, tab: "published" },
    { label: "Feilet", value: count("FAILED"), icon: AlertTriangle, tab: "failed" },
    { label: "Kontoer koblet", value: accounts, icon: Plug, href: "/accounts" },
  ];

  return (
    <div className="flex flex-col gap-6">
      <AutoRefresh />
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Dashboard</h1>
          <p className="text-muted-foreground text-sm">Hei{user.name ? `, ${user.name}` : ""}! Her er innholdet ditt.</p>
        </div>
        <Button asChild>
          <Link href="/posts/new"><PlusCircle /> Ny post</Link>
        </Button>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map((s) => (
          <Link key={s.label} href={s.href ?? `/dashboard?tab=${s.tab}`}>
            <Card className="hover:bg-accent/50 gap-2 py-4 transition-colors">
              <CardHeader className="flex-row items-center justify-between px-4">
                <CardTitle className="text-muted-foreground text-sm font-medium">{s.label}</CardTitle>
                <s.icon className="text-muted-foreground size-4" />
              </CardHeader>
              <CardContent className="px-4 text-2xl font-semibold">{s.value}</CardContent>
            </Card>
          </Link>
        ))}
      </div>

      <div className="flex gap-1 border-b">
        {(Object.keys(TABS) as TabKey[]).map((k) => (
          <Link
            key={k}
            href={`/dashboard?tab=${k}`}
            className={cn(
              "-mb-px border-b-2 px-3 py-2 text-sm font-medium",
              k === tab ? "border-foreground" : "text-muted-foreground hover:text-foreground border-transparent"
            )}
          >
            {TABS[k].label}
          </Link>
        ))}
      </div>

      {posts.length === 0 ? (
        <Card className="items-center py-12 text-center">
          <p className="text-muted-foreground">Ingenting her ennå.</p>
          <Button asChild variant="outline">
            <Link href="/posts/new"><PlusCircle /> Lag din første post</Link>
          </Button>
        </Card>
      ) : (
        <div className="flex flex-col gap-3">
          {posts.map((p) => (
            <PostCard key={p.id} post={p} />
          ))}
        </div>
      )}
    </div>
  );
}
