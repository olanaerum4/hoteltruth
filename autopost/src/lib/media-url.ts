/** Public URL for stored media (pure — safe to import from any component). */
export function mediaUrl(keyOrUrl: string, absolute = false) {
  if (/^https?:\/\//.test(keyOrUrl)) return keyOrUrl; // Vercel Blob URL
  const rel = `/api/media/${encodeURIComponent(keyOrUrl)}`;
  return absolute ? `${appUrl()}${rel}` : rel;
}

export function appUrl() {
  return (process.env.APP_URL || process.env.NEXTAUTH_URL || "http://localhost:3000").replace(/\/$/, "");
}
