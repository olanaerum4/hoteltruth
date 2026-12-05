import { mkdir, readFile, writeFile, unlink } from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";

/**
 * Local-disk media storage. Swap this module for S3/R2/Vercel Blob in
 * production — the rest of the app only uses these functions.
 */
const UPLOAD_DIR = path.resolve(/* turbopackIgnore: true */ process.cwd(), process.env.UPLOAD_DIR ?? "./storage/uploads");

export const MAX_UPLOAD_BYTES = 200 * 1024 * 1024; // 200 MB

export type MediaType = "image" | "video";

export function mediaTypeFromMime(mime: string): MediaType | null {
  if (mime.startsWith("image/")) return "image";
  if (mime.startsWith("video/")) return "video";
  return null;
}

export async function saveUpload(file: File): Promise<{ key: string; mime: string; type: MediaType }> {
  const type = mediaTypeFromMime(file.type);
  if (!type) throw new Error("Kun bilde- og videofiler støttes");
  if (file.size > MAX_UPLOAD_BYTES) throw new Error("Filen er for stor (maks 200 MB)");
  const ext = path.extname(file.name).toLowerCase().replace(/[^.a-z0-9]/g, "") || "";
  const key = `${randomUUID()}${ext}`;
  await mkdir(UPLOAD_DIR, { recursive: true });
  await writeFile(path.join(UPLOAD_DIR, key), Buffer.from(await file.arrayBuffer()));
  return { key, mime: file.type, type };
}

/** basename() strips any "../" so keys can never escape the upload dir. */
function safePath(key: string) {
  return path.join(UPLOAD_DIR, path.basename(key));
}

export async function readMedia(key: string): Promise<Buffer> {
  return readFile(safePath(key));
}

export async function deleteMedia(key: string) {
  await unlink(safePath(key)).catch(() => {});
}

export { mediaUrl } from "@/lib/media-url";
