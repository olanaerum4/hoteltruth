import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ExternalLink, FlaskConical } from "lucide-react";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { getPlatform } from "@/lib/platforms";
import { PlatformIcon } from "@/components/platform-badge";
import { StatusBadge } from "@/components/status-badge";
import { LocalTime } from "@/components/local-time";
import { PostActions } from "@/components/post-actions";
import { AutoRefresh } from "@/components/auto-refresh";
import { MediaThumb } from "@/components/post-card";

export const metadata = { title: "Post" };

export default async function PostPage({ params }: PageProps<"/posts/[id]">) {
  const user = await requireUser();
  const { id } = await params;
  const post = await db.post.findFirst({ where: { id, userId: user.id }, include: { targets: true } });
  if (!post) notFound();
  const done = post.targets.filter((t) => t.status === "PUBLISHED").length;

  return (
    <div className="flex flex-col gap-6">
      {["SCHEDULED", "PUBLISHING"].includes(post.status) && <AutoRefresh ms={5000} />}
      <Link href="/dashboard" className="text-muted-foreground hover:text-foreground flex w-fit items-center gap-1.5 text-sm">
        <ArrowLeft className="size-4" /> Back to dashboard
      </Link>

      <div className="shadow-soft grid gap-6 rounded-2xl border bg-white p-6 md:grid-cols-[280px_1fr]">
        <MediaThumb post={post} className="aspect-[4/5] w-full" />
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap items-center gap-3">
            <StatusBadge status={post.status} />
            <span className="text-muted-foreground text-sm">
              {done} of {post.targets.length} platforms published
            </span>
          </div>
          <p className="rounded-xl bg-slate-50 p-4 text-[15px] leading-relaxed whitespace-pre-wrap">
            {post.caption || <span className="text-muted-foreground italic">(no caption)</span>}
          </p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
            <dt className="text-muted-foreground">Scheduled</dt>
            <dd><LocalTime iso={post.scheduledAt} relative /></dd>
            <dt className="text-muted-foreground">Published</dt>
            <dd><LocalTime iso={post.publishedAt} /></dd>
            <dt className="text-muted-foreground">Created</dt>
            <dd><LocalTime iso={post.createdAt} /></dd>
          </dl>
          <div className="mt-auto">
            <PostActions id={post.id} status={post.status} />
          </div>
        </div>
      </div>

      <section className="shadow-soft rounded-2xl border bg-white">
        <h2 className="border-b px-6 py-4 text-base font-semibold">Delivery</h2>
        <ul className="divide-y">
          {post.targets.map((t) => (
            <li key={t.id} className="flex flex-wrap items-center gap-4 px-6 py-4">
              <PlatformIcon id={t.platform} className="size-9 rounded-xl text-sm" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold">{getPlatform(t.platform)?.name ?? t.platform}</p>
                <p className="text-muted-foreground flex items-center gap-2 text-xs">
                  {t.attempts > 0 && <span>{t.attempts} attempt{t.attempts === 1 ? "" : "s"}</span>}
                  {t.simulated && (
                    <span className="flex items-center gap-1"><FlaskConical className="size-3" /> demo</span>
                  )}
                  {t.publishedAt && <LocalTime iso={t.publishedAt} />}
                </p>
                {t.error && <p className="mt-1.5 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{t.error}</p>}
              </div>
              <StatusBadge status={t.status} />
              {t.externalUrl && (
                <a
                  href={t.externalUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center gap-1 rounded-full border px-3 py-1 text-xs font-medium hover:border-pink-300 hover:bg-pink-50"
                >
                  View post <ExternalLink className="size-3" />
                </a>
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
