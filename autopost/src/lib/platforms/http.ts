import { PublishError } from "./types";

/** fetch wrapper that throws PublishError with the API's error body. */
export async function fetchJson<T = unknown>(url: string, init: RequestInit & { label?: string } = {}): Promise<T> {
  const res = await fetch(url, init);
  const text = await res.text();
  let body: unknown = text;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {}
  if (!res.ok) {
    const detail = typeof body === "string" ? body : JSON.stringify(body);
    throw new PublishError(
      `${init.label ?? "API"} responded ${res.status}: ${detail.slice(0, 300)}`,
      res.status >= 500 || res.status === 429
    );
  }
  return body as T;
}

export function blobFrom(buf: Buffer, mime: string) {
  return new Blob([new Uint8Array(buf)], { type: mime });
}
