import { processDuePosts } from "@/lib/publisher";

/**
 * In-process scheduler for `next dev` / `next start` on a long-running server.
 * On serverless (Vercel), set SCHEDULER=off and hit /api/cron/publish every minute instead.
 */
const g = globalThis as unknown as { __autopostScheduler?: NodeJS.Timeout; __autopostBusy?: boolean };

export function startScheduler() {
  if (g.__autopostScheduler) return;
  const interval = Number(process.env.SCHEDULER_INTERVAL_MS ?? 30_000);
  const tick = async () => {
    if (g.__autopostBusy) return;
    g.__autopostBusy = true;
    try {
      const r = await processDuePosts();
      if (r.processed > 0) console.log(`[scheduler] behandlet ${r.processed} post(er)`, r.results);
    } catch (e) {
      console.error("[scheduler] tick feilet", e);
    } finally {
      g.__autopostBusy = false;
    }
  };
  g.__autopostScheduler = setInterval(tick, interval);
  setTimeout(tick, 3000);
  console.log(`[scheduler] startet (hvert ${interval / 1000}s)`);
}
