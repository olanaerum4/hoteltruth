import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { getUserId } from "@/lib/auth";
import { publishPost } from "@/lib/publisher";

export const maxDuration = 300;

/** "Publiser nå" / "Prøv igjen" — publishes every target that isn't published yet. */
export async function POST(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const userId = await getUserId();
  if (!userId) return NextResponse.json({ error: "Ikke innlogget" }, { status: 401 });
  const { id } = await params;
  const post = await db.post.findFirst({ where: { id, userId } });
  if (!post) return NextResponse.json({ error: "Fant ikke posten" }, { status: 404 });
  const result = await publishPost(id, { force: true });
  if (result.skipped) return NextResponse.json({ error: "Posten publiseres allerede" }, { status: 409 });
  return NextResponse.json(result);
}
