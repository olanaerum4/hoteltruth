import path from "node:path";
import { db } from "@/lib/db";
import { reportError } from "@/lib/monitoring";
import { getPlatform, PublishError, type PublishMedia } from "@/lib/platforms";
import { simulatePublish } from "@/lib/platforms/simulated";
import { mediaUrl, readMedia } from "@/lib/storage";
import { decryptJson, encryptJson } from "@/lib/crypto";
import { refreshIfNeeded } from "@/lib/oauth";

const MAX_ATTEMPTS = 3;
const STUCK_AFTER_MS = 10 * 60 * 1000;

export type PostStatus = "DRAFT" | "SCHEDULED" | "PUBLISHING" | "PUBLISHED" | "PARTIAL" | "FAILED";

/**
 * Publishes a post to all its not-yet-published targets.
 * Concurrency-safe: the post is "claimed" with a conditional update, so two
 * workers (in-process scheduler + cron endpoint) never publish the same post twice.
 */
export async function publishPost(postId: string, opts: { force?: boolean } = {}) {
  const claimable: PostStatus[] = opts.force ? ["DRAFT", "SCHEDULED", "FAILED", "PARTIAL"] : ["SCHEDULED"];
  const claimed = await db.post.updateMany({
    where: { id: postId, status: { in: claimable } },
    data: { status: "PUBLISHING" },
  });
  if (claimed.count === 0) return { skipped: true as const };

  const post = await db.post.findUniqueOrThrow({
    where: { id: postId },
    include: { targets: true },
  });
  const accounts = await db.platformAccount.findMany({ where: { userId: post.userId } });

  const media: PublishMedia | undefined =
    post.mediaPath && post.mediaType && post.mediaMime
      ? {
          type: post.mediaType as "image" | "video",
          mime: post.mediaMime,
          filename: path.basename(new URL(post.mediaPath, "file:///").pathname),
          getBuffer: () => readMedia(post.mediaPath!),
          publicUrl: mediaUrl(post.mediaPath, true),
        }
      : undefined;

  const pending = post.targets.filter((t) => t.status !== "PUBLISHED");

  const results = await Promise.all(
    pending.map(async (target) => {
      const def = getPlatform(target.platform);
      const account = accounts.find((a) => a.platform === target.platform);
      const attempts = target.attempts + 1;
      try {
        if (!def) throw new PublishError(`Unknown platform: ${target.platform}`);
        let res;
        const simulated = !account;
        if (account) {
          // Real publish: decrypt, refresh OAuth token if needed, persist refreshed token
          const { creds, changed } = await refreshIfNeeded(def, decryptJson(account.credentials));
          if (changed) await db.platformAccount.update({ where: { id: account.id }, data: { credentials: encryptJson(creds) } });
          res = await def.publish({ caption: post.caption, media, credentials: creds, options: (target.options as Record<string, unknown> | null) ?? undefined });
        } else if (process.env.DEMO_MODE !== "off") {
          res = await simulatePublish(def, { caption: post.caption, media, credentials: {} });
        } else {
          throw new PublishError(`No ${def.name} account is connected`);
        }

        await db.postTarget.update({
          where: { id: target.id },
          data: {
            status: "PUBLISHED",
            simulated,
            accountId: account?.id ?? null,
            externalId: res.externalId ?? null,
            externalUrl: res.externalUrl ?? null,
            error: null,
            attempts,
            publishedAt: new Date(),
          },
        });
        return { ok: true, retry: false };
      } catch (err) {
        const retryable = err instanceof PublishError ? err.retryable : true;
        const message = err instanceof Error ? err.message : String(err);
        await db.postTarget.update({
          where: { id: target.id },
          data: { status: "FAILED", error: message.slice(0, 1000), attempts },
        });
        const retry = retryable && attempts < MAX_ATTEMPTS;
        // Only alert once a delivery has definitively failed (not on each retry).
        if (!retry) await reportError(err, { postId: post.id, platform: target.platform, attempts });
        return { ok: false, retry, attempts };
      }
    })
  );

  const all = await db.postTarget.findMany({ where: { postId } });
  const okCount = all.filter((t) => t.status === "PUBLISHED").length;
  const needsRetry = results.filter((r) => !r.ok && r.retry);

  let status: PostStatus;
  let scheduledAt = post.scheduledAt;
  if (okCount === all.length) status = "PUBLISHED";
  else if (needsRetry.length > 0) {
    // Exponential backoff: 1, 2, 4 minutes
    const maxAttempts = Math.max(...needsRetry.map((r) => r.attempts ?? 1));
    status = "SCHEDULED";
    scheduledAt = new Date(Date.now() + 60_000 * 2 ** (maxAttempts - 1));
  } else status = okCount > 0 ? "PARTIAL" : "FAILED";

  await db.post.update({
    where: { id: postId },
    data: { status, scheduledAt, publishedAt: okCount > 0 ? post.publishedAt ?? new Date() : null },
  });
  return { skipped: false as const, status, published: okCount, total: all.length };
}

/** Called by the scheduler tick and the cron endpoint. */
export async function processDuePosts(limit = 10) {
  // Recover posts stuck in PUBLISHING (e.g. server restarted mid-publish)
  await db.post.updateMany({
    where: { status: "PUBLISHING", updatedAt: { lt: new Date(Date.now() - STUCK_AFTER_MS) } },
    data: { status: "SCHEDULED" },
  });

  const due = await db.post.findMany({
    where: { status: "SCHEDULED", scheduledAt: { lte: new Date() } },
    orderBy: { scheduledAt: "asc" },
    take: limit,
    select: { id: true },
  });

  const results = [];
  for (const { id } of due) {
    try {
      results.push({ id, ...(await publishPost(id)) });
    } catch (e) {
      await reportError(e, { postId: id, stage: "processDuePosts" });
      results.push({ id, error: (e as Error).message });
    }
  }
  return { processed: due.length, results };
}
