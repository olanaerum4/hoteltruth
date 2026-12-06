import Link from "next/link";
import { CheckCircle2, Clock, XCircle, FlaskConical, Film, Type } from "lucide-react";
import type { Post, PostTarget } from "@prisma/client";
import { PlatformIcon } from "@/components/platform-badge";
import { StatusBadge } from "@/components/status-badge";
import { LocalTime } from "@/components/local-time";
import { PostActions } from "@/components/post-actions";
import { mediaUrl } from "@/lib/media-url";
import { cn } from "@/lib/utils";

export function TargetIcon({ status, className }: { status: string; className?: string }) {
  if (status === "PUBLISHED") return <CheckCircle2 className={cn("size-3.5 text-emerald-500", className)} />;
  if (status === "FAILED") return <XCircle className={cn("size-3.5 text-rose-500", className)} />;
  return <Clock className={cn("size-3.5 text-slate-400", className)} />;
}

export function MediaThumb({ post, className = "size-24" }: { post: Post; className?: string }) {
  if (!post.mediaPath)
    return (
      <div className={cn("flex shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-slate-100 to-slate-50 text-slate-400", className)}>
        <Type className="size-6" />
      </div>
    );
  const src = mediaUrl(post.mediaPath);
  return (
    <div className={cn("relative shrink-0 overflow-hidden rounded-xl bg-slate-100", className)}>
      {post.mediaType === "video" ? (
        <video src={src} muted preload="metadata" className="size-full object-cover" />
      ) : (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={src} alt="" className="size-full object-cover" />
      )}
      {post.mediaType === "video" && (
        <span className="absolute right-1.5 bottom-1.5 rounded-md bg-black/55 p-1 text-white">
          <Film className="size-3" />
        </span>
      )}
    </div>
  );
}

export function PostCard({ post }: { post: Post & { targets: PostTarget[] } }) {
  const when = ["PUBLISHED", "PARTIAL"].includes(post.status) ? post.publishedAt : post.scheduledAt;
  return (
    <div className="group shadow-soft flex gap-5 rounded-2xl border bg-white p-4 transition-shadow hover:shadow-lift">
      <Link href={`/posts/${post.id}`}>
        <MediaThumb post={post} />
      </Link>
      <div className="flex min-w-0 flex-1 flex-col gap-2.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <StatusBadge status={post.status} />
          <span className="text-muted-foreground text-xs">
            {post.status === "DRAFT" ? "Not scheduled" : <LocalTime iso={when} relative />}
          </span>
        </div>
        <Link href={`/posts/${post.id}`} className="line-clamp-2 text-sm leading-relaxed text-slate-800 hover:text-pink-700">
          {post.caption || <span className="text-muted-foreground italic">(no caption)</span>}
        </Link>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            {post.targets.map((t) => (
              <span key={t.id} className="relative" title={t.error ?? `${t.platform}: ${t.status.toLowerCase()}`}>
                <PlatformIcon id={t.platform} className="size-7 rounded-lg" />
                <span className="absolute -right-1 -bottom-1 rounded-full bg-white">
                  {t.simulated && t.status === "PUBLISHED" ? (
                    <FlaskConical className="size-3.5 text-slate-400" />
                  ) : (
                    <TargetIcon status={t.status} />
                  )}
                </span>
              </span>
            ))}
          </div>
          <div className="opacity-100 transition-opacity md:opacity-0 md:group-hover:opacity-100">
            <PostActions id={post.id} status={post.status} />
          </div>
        </div>
      </div>
    </div>
  );
}
