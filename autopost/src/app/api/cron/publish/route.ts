import { NextResponse } from "next/server";
import { processDuePosts } from "@/lib/publisher";

/**
 * External scheduler hook (Vercel Cron, GitHub Actions, cron-job.org ...).
 *   curl -H "Authorization: Bearer $CRON_SECRET" https://your-app/api/cron/publish
 */
async function handle(req: Request) {
  const secret = process.env.CRON_SECRET;
  if (!secret || req.headers.get("authorization") !== `Bearer ${secret}`) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }
  return NextResponse.json(await processDuePosts());
}

export const maxDuration = 300;

export const GET = handle;
export const POST = handle;
