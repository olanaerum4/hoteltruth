import path from "node:path";
import { readMedia } from "@/lib/storage";

const MIME: Record<string, string> = {
  ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".webp": "image/webp",
  ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".m4v": "video/x-m4v",
};

/** Serves uploaded media. Keys are random UUIDs, so URLs are unguessable (platforms like Instagram need a public URL). */
export async function GET(_req: Request, { params }: { params: Promise<{ key: string }> }) {
  const { key } = await params;
  try {
    const buf = await readMedia(key);
    return new Response(new Uint8Array(buf), {
      headers: {
        "content-type": MIME[path.extname(key).toLowerCase()] ?? "application/octet-stream",
        "cache-control": "private, max-age=3600",
      },
    });
  } catch {
    return new Response("Not found", { status: 404 });
  }
}
