import type { IconType } from "react-icons";
import {
  FaBluesky,
  FaDiscord,
  FaFacebook,
  FaInstagram,
  FaLinkedinIn,
  FaMastodon,
  FaTelegram,
  FaTiktok,
  FaXTwitter,
  FaYoutube,
} from "react-icons/fa6";
import { getPlatform } from "@/lib/platforms";
import { cn } from "@/lib/utils";

/** Official brand marks + brand colors. */
const brands: Record<string, { Icon: IconType; bg: string; fg?: string }> = {
  tiktok: { Icon: FaTiktok, bg: "#000000" },
  instagram: {
    Icon: FaInstagram,
    bg: "radial-gradient(circle at 30% 107%, #fdf497 0%, #fdf497 5%, #fd5949 45%, #d6249f 60%, #285AEB 90%)",
  },
  youtube: { Icon: FaYoutube, bg: "#FF0000" },
  facebook: { Icon: FaFacebook, bg: "#0866FF" },
  x: { Icon: FaXTwitter, bg: "#000000" },
  linkedin: { Icon: FaLinkedinIn, bg: "#0A66C2" },
  discord: { Icon: FaDiscord, bg: "#5865F2" },
  telegram: { Icon: FaTelegram, bg: "#26A5E4" },
  bluesky: { Icon: FaBluesky, bg: "#1185FE" },
  mastodon: { Icon: FaMastodon, bg: "#6364FF" },
};

/** The bare brand mark (no tile), in brand color unless `mono`. */
export function PlatformLogo({ id, className, mono }: { id: string; className?: string; mono?: boolean }) {
  const b = brands[id];
  if (!b) return null;
  const color = mono ? undefined : b.bg.startsWith("#") ? b.bg : "#E1306C";
  return <b.Icon aria-label={getPlatform(id)?.name ?? id} className={cn("size-5 shrink-0", className)} style={{ color }} />;
}

/** App-icon style tile: brand background with a white mark. */
export function PlatformIcon({ id, className }: { id: string; className?: string }) {
  const p = getPlatform(id);
  const b = brands[id];
  return (
    <span
      title={p?.name ?? id}
      className={cn("inline-flex size-6 shrink-0 items-center justify-center rounded-md text-white", className)}
      style={{ background: b?.bg ?? "#64748b" }}
    >
      {b ? <b.Icon className="size-[58%]" /> : (p?.name ?? id).slice(0, 1)}
    </span>
  );
}

export function PlatformBadge({ id, className }: { id: string; className?: string }) {
  const p = getPlatform(id);
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full border bg-white py-0.5 pr-2.5 pl-1 text-xs font-medium", className)}>
      <PlatformIcon id={id} className="size-5 rounded-full" />
      {p?.name ?? id}
    </span>
  );
}
