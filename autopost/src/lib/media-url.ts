/** Public URL for uploaded media (pure — safe to import from any component). */
export function mediaUrl(key: string, absolute = false) {
  const rel = `/api/media/${encodeURIComponent(key)}`;
  return absolute ? `${process.env.APP_URL ?? "http://localhost:3000"}${rel}` : rel;
}
