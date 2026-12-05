import Link from "next/link";
import { CheckCircle2, Clock, XCircle, FlaskConical, ImageIcon, Film, Type } from "lucide-react";
import type { Post, PostTarget } from "@prisma/client";
import { Card } from "@/components/ui/card";
import { PlatformBadge } from "@/components/platform-badge";
import { StatusBadge } from "@/components/status-badge";
import { LocalTime } from "@/components/local-time";
import { PostActions } from "@/components/post-actions";
import { mediaUrl } from "@/lib/media-url";

export function TargetIcon({ status }: { status: string }) {
  if (status === "PUBLISHED") return <CheckCircle2 className="size-3.5 text-emerald-600" />;
  if (status === "FAILED") return <XCircle className="text-destructive size-3.5" />;
  return <Clock className="text-muted-foreground size-3.5" />;
}

export function MediaThumb({ post, className = "size-20" }: { post: Post; className?: string }) {
  if (!post.mediaPath)
    return (
      <div className={`bg-muted text-muted-foreground flex shrink-0 items-center justify-center rounded-lg ${className}`}>
        <Type className="size-6" />
      </div>
    );
  const src = mediaUrl(post.mediaPath);
  return (
    <div className={`bg-muted relative shrink-0 overflow-hidden rounded-lg ${className}`}>
      {post.mediaType === "video" ? (
        <video src={src} muted preload="metadata" className="size-full object-cover" />
      ) : (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={src} alt="" className="size-full object-cover" />
      )}
      <span className="absolute right-1 bottom-1 rounded bg-black/60 p-0.5 text-white">
        {post.mediaType === "video" ? <Film className="size-3" /> : <ImageIcon className="size-3" />}
      </span>
    </div>
  );
}

export function PostCard({ post }: { post: Post & { targets: PostTarget[] } }) {
  const when = ["PUBLISHED", "PARTIAL"].includes(post.status) ? post.publishedAt : post.scheduledAt;
  return (
    <Card className="flex-row gap-4 p-4">
      <Link href={`/posts/${post.id}`}>
        <MediaThumb post={post} />
      </Link>
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={post.status} />
          <span className="text-muted-foreground text-xs">
            {post.status === "DRAFT" ? "Ikke planlagt" : <LocalTime iso={when} relative />}
          </span>
        </div>
        <Link href={`/posts/${post.id}`} className="line-clamp-2 text-sm hover:underline">
          {post.caption || <span className="text-muted-foreground italic">(ingen tekst)</span>}
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          {post.targets.map((t) => (
            <span key={t.id} className="inline-flex items-center gap-1" title={t.error ?? undefined}>
              <PlatformBadge id={t.platform} />
              <TargetIcon status={t.status} />
              {t.simulated && <FlaskConical className="text-muted-foreground size-3.5" aria-label="simulert" />}
            </span>
          ))}
        </div>
        <PostActions id={post.id} status={post.status} />
      </div>
    </Card>
  );
}
