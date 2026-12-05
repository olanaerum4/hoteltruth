import { NextResponse } from "next/server";
import { z } from "zod";
import { db } from "@/lib/db";
import { getUserId } from "@/lib/auth";
import { getPlatform, isPlatformId } from "@/lib/platforms";
import { isOwnMediaRef, mediaTypeFromMime } from "@/lib/storage";
import { publishPost } from "@/lib/publisher";

const schema = z.object({
  caption: z.string().trim().max(63206),
  platforms: z.array(z.string()).min(1, "Velg minst én plattform"),
  mode: z.enum(["now", "schedule", "draft"]),
  scheduledAt: z.string().datetime().optional(),
  media: z
    .object({ url: z.string().min(1), mime: z.string(), size: z.number().int().nonnegative() })
    .optional(),
});

// Publishing to several platforms (video processing) can take minutes.
export const maxDuration = 300;

export async function GET() {
  const userId = await getUserId();
  if (!userId) return NextResponse.json({ error: "Ikke innlogget" }, { status: 401 });
  const posts = await db.post.findMany({
    where: { userId },
    include: { targets: true },
    orderBy: { createdAt: "desc" },
  });
  return NextResponse.json(posts);
}

export async function POST(req: Request) {
  const userId = await getUserId();
  if (!userId) return NextResponse.json({ error: "Ikke innlogget" }, { status: 401 });

  const parsed = schema.safeParse(await req.json().catch(() => ({})));
  if (!parsed.success) {
    return NextResponse.json({ error: parsed.error.issues[0]?.message ?? "Ugyldig input" }, { status: 400 });
  }
  const { caption, mode, scheduledAt, media } = parsed.data;
  const platformIds = [...new Set(parsed.data.platforms)].filter(isPlatformId);
  if (platformIds.length === 0) return NextResponse.json({ error: "Ugyldige plattformer" }, { status: 400 });
  if (!media && !caption) return NextResponse.json({ error: "Legg til tekst eller media" }, { status: 400 });
  if (media && !isOwnMediaRef(media.url)) return NextResponse.json({ error: "Ugyldig media-referanse" }, { status: 400 });

  // Validate against each selected platform's capabilities
  const mediaKind = media ? mediaTypeFromMime(media.mime) : null;
  if (media && !mediaKind) return NextResponse.json({ error: "Kun bilde eller video" }, { status: 400 });
  for (const id of platformIds) {
    const p = getPlatform(id)!;
    if (p.requiresMedia && !mediaKind) return NextResponse.json({ error: `${p.name} krever bilde eller video` }, { status: 400 });
    if (mediaKind && !p.supports[mediaKind])
      return NextResponse.json({ error: `${p.name} støtter ikke ${mediaKind === "video" ? "video" : "bilder"}` }, { status: 400 });
    if (!mediaKind && !p.supports.text) return NextResponse.json({ error: `${p.name} støtter ikke rene tekstposter` }, { status: 400 });
    if (caption.length > p.maxCaptionLength)
      return NextResponse.json({ error: `Teksten er for lang for ${p.name} (maks ${p.maxCaptionLength} tegn)` }, { status: 400 });
  }

  let when: Date | null = null;
  if (mode === "schedule") {
    if (!scheduledAt) return NextResponse.json({ error: "Velg dato og tid" }, { status: 400 });
    when = new Date(scheduledAt);
    if (when.getTime() < Date.now() - 60_000)
      return NextResponse.json({ error: "Tidspunktet er i fortiden" }, { status: 400 });
  }

  const post = await db.post.create({
    data: {
      userId,
      caption,
      mediaPath: media?.url,
      mediaType: mediaKind,
      mediaMime: media?.mime,
      mediaSize: media?.size,
      status: mode === "draft" ? "DRAFT" : "SCHEDULED",
      scheduledAt: mode === "now" ? new Date() : when,
      targets: { create: platformIds.map((platform) => ({ platform })) },
    },
  });

  if (mode === "now") {
    const result = await publishPost(post.id);
    return NextResponse.json({ id: post.id, result });
  }
  return NextResponse.json({ id: post.id });
}
