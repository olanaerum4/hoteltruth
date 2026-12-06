import { mkdir, readFile, writeFile, unlink } from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { del } from "@vercel/blob";

/**
 * Media storage. Two backends:
 *  - "blob":  Vercel Blob (browser uploads directly → no serverless body-size limit, public URLs)
 *  - "local": files on disk under UPLOAD_DIR (dev / single server)
 * Stored value in Post.mediaPath is either a blob URL or a local key.
 */
export type StorageMode = "blob" | "local";
export const storageMode = (): StorageMode => (process.env.BLOB_READ_WRITE_TOKEN ? "blob" : "local");

const UPLOAD_DIR = path.resolve(/* turbopackIgnore: true */ process.cwd(), process.env.UPLOAD_DIR ?? "./storage/uploads");

export const MAX_UPLOAD_BYTES = 500 * 1024 * 1024; // 500 MB
export const ALLOWED_TYPES = ["image/jpeg", "image/png", "image/webp", "image/gif", "video/mp4", "video/quicktime", "video/webm"];

export type MediaType = "image" | "video";

export function mediaTypeFromMime(mime: string): MediaType | null {
  if (mime.startsWith("image/")) return "image";
  if (mime.startsWith("video/")) return "video";
  return null;
}

const isUrl = (v: string) => /^https?:\/\//.test(v);

/** Only accept media references that point at our own storage. */
export function isOwnMediaRef(ref: string) {
  if (isUrl(ref)) {
    try {
      return new URL(ref).hostname.endsWith(".blob.vercel-storage.com");
    } catch {
      return false;
    }
  }
  return /^[0-9a-f-]{36}\.[a-z0-9]{1,5}$/.test(ref);
}

/** Local-mode upload (blob mode uploads straight from the browser). */
export async function saveLocalUpload(file: File): Promise<string> {
  if (!ALLOWED_TYPES.includes(file.type)) throw new Error("Unsupported file type (JPG, PNG, WebP, GIF, MP4, MOV, WebM)");
  if (file.size > MAX_UPLOAD_BYTES) throw new Error("File is too large (max 500 MB)");
  const ext = path.extname(file.name).toLowerCase().replace(/[^.a-z0-9]/g, "").slice(0, 6) || ".bin";
  const key = `${randomUUID()}${ext}`;
  await mkdir(UPLOAD_DIR, { recursive: true });
  await writeFile(path.join(/* turbopackIgnore: true */ UPLOAD_DIR, key), Buffer.from(await file.arrayBuffer()));
  return key;
}

/** basename() strips any "../" so keys can never escape the upload dir. */
function localPath(key: string) {
  return path.join(/* turbopackIgnore: true */ UPLOAD_DIR, path.basename(key));
}

export async function readMedia(ref: string): Promise<Buffer> {
  if (isUrl(ref)) {
    const res = await fetch(ref);
    if (!res.ok) throw new Error(`Could not fetch media (${res.status})`);
    return Buffer.from(await res.arrayBuffer());
  }
  return readFile(localPath(ref));
}

export async function deleteMedia(ref: string) {
  try {
    if (isUrl(ref)) await del(ref);
    else await unlink(localPath(ref));
  } catch {}
}

export { mediaUrl } from "@/lib/media-url";
