import Link from "next/link";
import Image from "next/image";
import { cn } from "@/lib/utils";

export function Logo({ href = "/", className }: { href?: string; className?: string }) {
  return (
    <Link href={href} className={cn("flex items-center gap-2.5 font-semibold tracking-tight", className)}>
      <Image src="/icon.png" alt="" width={32} height={32} className="rounded-[9px] shadow-sm" />
      <span className="font-[family-name:var(--font-display)] text-lg">AutoPost</span>
    </Link>
  );
}
