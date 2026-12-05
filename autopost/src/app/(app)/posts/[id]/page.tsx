import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ExternalLink, FlaskConical } from "lucide-react";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PlatformBadge } from "@/components/platform-badge";
import { StatusBadge } from "@/components/status-badge";
import { LocalTime } from "@/components/local-time";
import { PostActions } from "@/components/post-actions";
import { AutoRefresh } from "@/components/auto-refresh";
import { MediaThumb, TargetIcon } from "@/components/post-card";

export default async function PostPage({ params }: PageProps<"/posts/[id]">) {
  const user = await requireUser();
  const { id } = await params;
  const post = await db.post.findFirst({ where: { id, userId: user.id }, include: { targets: true } });
  if (!post) notFound();

  return (
    <div className="flex flex-col gap-6">
      {["SCHEDULED", "PUBLISHING"].includes(post.status) && <AutoRefresh ms={5000} />}
      <Link href="/dashboard" className="text-muted-foreground flex items-center gap-1 text-sm hover:underline">
        <ArrowLeft className="size-4" /> Tilbake
      </Link>
      <div className="flex flex-col gap-6 md:flex-row">
        <MediaThumb post={post} className="aspect-square w-full md:w-72" />
        <div className="flex flex-1 flex-col gap-3">
          <div className="flex items-center gap-2">
            <StatusBadge status={post.status} />
          </div>
          <dl className="text-muted-foreground grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            <dt>Planlagt</dt><dd className="text-foreground"><LocalTime iso={post.scheduledAt} relative /></dd>
            <dt>Publisert</dt><dd className="text-foreground"><LocalTime iso={post.publishedAt} /></dd>
            <dt>Opprettet</dt><dd className="text-foreground"><LocalTime iso={post.createdAt} /></dd>
          </dl>
          <p className="bg-muted/50 rounded-lg border p-3 text-sm whitespace-pre-wrap">
            {post.caption || <span className="text-muted-foreground italic">(ingen tekst)</span>}
          </p>
          <PostActions id={post.id} status={post.status} />
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Plattformer</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col divide-y">
          {post.targets.map((t) => (
            <div key={t.id} className="flex flex-wrap items-center gap-3 py-3">
              <PlatformBadge id={t.platform} />
              <span className="flex items-center gap-1 text-sm">
                <TargetIcon status={t.status} /> <StatusBadge status={t.status} />
              </span>
              {t.simulated && (
                <span className="text-muted-foreground flex items-center gap-1 text-xs">
                  <FlaskConical className="size-3" /> simulert
                </span>
              )}
              {t.attempts > 0 && <span className="text-muted-foreground text-xs">{t.attempts} forsøk</span>}
              {t.externalUrl && (
                <a href={t.externalUrl} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-sm underline">
                  Åpne <ExternalLink className="size-3" />
                </a>
              )}
              {t.error && <p className="text-destructive w-full text-xs">{t.error}</p>}
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
