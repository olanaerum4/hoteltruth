import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { getUserId } from "@/lib/auth";
import { deleteMedia } from "@/lib/storage";

export async function DELETE(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const userId = await getUserId();
  if (!userId) return NextResponse.json({ error: "Ikke innlogget" }, { status: 401 });
  const { id } = await params;
  const post = await db.post.findFirst({ where: { id, userId } });
  if (!post) return NextResponse.json({ error: "Fant ikke posten" }, { status: 404 });
  await db.post.delete({ where: { id } });
  if (post.mediaPath) await deleteMedia(post.mediaPath);
  return NextResponse.json({ ok: true });
}
