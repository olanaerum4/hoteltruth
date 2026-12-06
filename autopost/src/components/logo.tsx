import Link from "next/link";
import { cn } from "@/lib/utils";

/** Mark: a stack of queued posts, the top one going out. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={cn("size-8", className)}>
      <rect width="32" height="32" rx="8" fill="#111114" />
      <rect x="8" y="9" width="11" height="3" rx="1.5" fill="#F2346E" />
      <rect x="8" y="14.5" width="16" height="3" rx="1.5" fill="#fff" opacity=".9" />
      <rect x="8" y="20" width="13" height="3" rx="1.5" fill="#fff" opacity=".45" />
      <circle cx="23" cy="10.5" r="2" fill="#F2346E" />
    </svg>
  );
}

export function Logo({ href = "/", className }: { href?: string; className?: string }) {
  return (
    <Link href={href} className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      <span className="font-[family-name:var(--font-display)] text-xl font-semibold tracking-tight">autopost</span>
    </Link>
  );
}
