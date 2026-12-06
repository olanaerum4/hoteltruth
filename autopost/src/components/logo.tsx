import Link from "next/link";
import { cn } from "@/lib/utils";

/** Postkite mark: a kite whose tail splits three ways – one post, many platforms. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" aria-hidden className={cn("size-8", className)}>
  <rect width="64" height="64" rx="15" fill="#111114"/>
  <g transform="rotate(-18 32 31)">
    <path d="M32 5 L15 21 L32 21 Z" fill="#FF6B94"/>
    <path d="M32 5 L49 21 L32 21 Z" fill="#FF3D74"/>
    <path d="M15 21 L32 43 L32 21 Z" fill="#E02560"/>
    <path d="M49 21 L32 43 L32 21 Z" fill="#B3124A"/>
    <g fill="none" strokeLinecap="round" strokeWidth="2.3">
      <path d="M32 43 C 31 50, 25 53, 20 57" stroke="#fff"/>
      <path d="M32 43 C 32 50, 31 54, 32 60" stroke="#fff" opacity=".7"/>
      <path d="M32 43 C 33 50, 38 52, 43 56" stroke="#fff" opacity=".45"/>
    </g>
  </g>
    </svg>
  );
}

export function Logo({ href = "/", className }: { href?: string; className?: string }) {
  return (
    <Link href={href} className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      <span className="font-[family-name:var(--font-display)] text-xl font-semibold tracking-tight">postkite</span>
    </Link>
  );
}
