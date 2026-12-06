import Link from "next/link";
import { Plus, CalendarClock, CheckCircle2, AlertTriangle, Plug, ArrowRight } from "lucide-react";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { PostCard } from "@/components/post-card";
import { PageHeader } from "@/components/page-header";
import { AutoRefresh } from "@/components/auto-refresh";
import { cn } from "@/lib/utils";
import { ResendVerification } from "../settings/forms";

export const metadata = { title: "Dashboard" };

const TABS = {
  upcoming: { label: "Scheduled", statuses: ["SCHEDULED", "PUBLISHING"] },
  published: { label: "Published", statuses: ["PUBLISHED", "PARTIAL"] },
  failed: { label: "Failed", statuses: ["FAILED"] },
  drafts: { label: "Drafts", statuses: ["DRAFT"] },
};
type TabKey = keyof typeof TABS;

export default async function DashboardPage({ searchParams }: PageProps<"/dashboard">) {
  const user = await requireUser();
  const { tab: rawTab } = await searchParams;
  const tab: TabKey = typeof rawTab === "string" && rawTab in TABS ? (rawTab as TabKey) : "upcoming";

  const [me, counts, accounts, posts] = await Promise.all([
    db.user.findUnique({ where: { id: user.id }, select: { emailVerifiedAt: true, email: true } }),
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
    { label: "Scheduled", value: count("SCHEDULED", "PUBLISHING"), icon: CalendarClock, tab: "upcoming", tone: "text-sky-600" },
    { label: "Published", value: count("PUBLISHED", "PARTIAL"), icon: CheckCircle2, tab: "published", tone: "text-emerald-600" },
    { label: "Failed", value: count("FAILED"), icon: AlertTriangle, tab: "failed", tone: "text-rose-600" },
    { label: "Connected accounts", value: accounts, icon: Plug, href: "/accounts", tone: "text-slate-400" },
  ];

  return (
    <div>
      <AutoRefresh />
      <PageHeader
        title={user.name ? `Hi, ${user.name.split(" ")[0]}` : "Dashboard"}
        description="Here's what's going out across your channels."
        action={
          <Button asChild size="lg" className="rounded-full">
            <Link href="/posts/new"><Plus /> New post</Link>
          </Button>
        }
      />

      {me && !me.emailVerifiedAt && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-5 py-3 text-sm">
          <span>
            <span className="font-semibold">Confirm your email.</span>
            <span className="text-muted-foreground"> We sent a link to {me.email}.</span>
          </span>
          <ResendVerification />
        </div>
      )}

      {accounts === 0 && (
        <Link
          href="/accounts"
          className="mb-6 flex items-center justify-between gap-4 rounded-xl border bg-white px-5 py-4 text-sm transition-colors hover:border-slate-300"
        >
          <span>
            <span className="font-semibold">Connect your first account</span>
            <span className="text-muted-foreground">
              {process.env.DEMO_MODE === "off" ? " to start publishing." : " – until then, posts run in demo mode."}
            </span>
          </span>
          <ArrowRight className="size-4" />
        </Link>
      )}

      <div className="mb-8 grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map((s) => (
          <Link
            key={s.label}
            href={s.href ?? `/dashboard?tab=${s.tab}`}
            className="rounded-xl border bg-white p-5 transition-colors hover:border-slate-300"
          >
            <p className="text-muted-foreground flex items-center justify-between text-sm">
              {s.label} <s.icon className={cn("size-4", s.tone)} />
            </p>
            <p className="mt-3 font-[family-name:var(--font-display)] text-4xl font-semibold tabular-nums">{s.value}</p>
          </Link>
        ))}
      </div>

      <div className="mb-5 inline-flex rounded-full border bg-white p-1 shadow-sm">
        {(Object.keys(TABS) as TabKey[]).map((k) => (
          <Link
            key={k}
            href={`/dashboard?tab=${k}`}
            className={cn(
              "rounded-full px-4 py-1.5 text-sm font-medium transition-colors",
              k === tab ? "bg-slate-900 text-white" : "text-slate-600 hover:text-slate-900"
            )}
          >
            {TABS[k].label}
          </Link>
        ))}
      </div>

      {posts.length === 0 ? (
        <div className="flex flex-col items-center rounded-2xl border border-dashed bg-white px-6 py-16 text-center">
          <CalendarClock className="mb-4 size-8 text-slate-300" />
          <h3 className="text-lg font-semibold">Nothing here yet</h3>
          <p className="text-muted-foreground mt-1 mb-6 max-w-sm text-sm">
            {tab === "upcoming" ? "Schedule a post and it will show up here until it goes live." : "Posts will appear here as you create them."}
          </p>
          <Button asChild className="rounded-full">
            <Link href="/posts/new"><Plus /> Create a post</Link>
          </Button>
        </div>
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
