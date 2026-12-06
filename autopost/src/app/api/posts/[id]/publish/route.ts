import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { getUserId } from "@/lib/auth";
import { publishPost } from "@/lib/publisher";

export const maxDuration = 300;

/** "Publish now" / "Retry" — publishes every target that isn't published yet. */
export async function POST(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const userId = await getUserId();
  if (!userId) return NextResponse.json({ error: "Not signed in" }, { status: 401 });
  const { id } = await params;
  const post = await db.post.findFirst({ where: { id, userId } });
  if (!post) return NextResponse.json({ error: "Post not found" }, { status: 404 });
  const result = await publishPost(id, { force: true });
  if (result.skipped) return NextResponse.json({ error: "This post is already being published" }, { status: 409 });
  return NextResponse.json(result);
}
