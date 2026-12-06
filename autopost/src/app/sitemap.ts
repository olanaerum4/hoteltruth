import type { MetadataRoute } from "next";
import { appUrl } from "@/lib/media-url";

export default function sitemap(): MetadataRoute.Sitemap {
  const base = appUrl();
  return ["", "/register", "/login", "/privacy", "/terms", "/data-deletion"].map((p) => ({
    url: `${base}${p}`,
    changeFrequency: p === "" ? "weekly" : "monthly",
    priority: p === "" ? 1 : 0.5,
  }));
}
