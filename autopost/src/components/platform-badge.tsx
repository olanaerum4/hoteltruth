import { getPlatform } from "@/lib/platforms";
import { cn } from "@/lib/utils";

/** Square glyph with the platform's brand color. */
export function PlatformIcon({ id, className }: { id: string; className?: string }) {
  const p = getPlatform(id);
  const glyph = p?.id === "x" ? "𝕏" : (p?.name ?? id).slice(0, 1);
  return (
    <span
      title={p?.name ?? id}
      className={cn(
        "inline-flex size-6 shrink-0 items-center justify-center rounded-md text-[11px] font-bold shadow-sm",
        p?.color ?? "bg-muted",
        className
      )}
    >
      {glyph}
    </span>
  );
}

export function PlatformBadge({ id, className }: { id: string; className?: string }) {
  const p = getPlatform(id);
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full border bg-white py-0.5 pr-2.5 pl-0.5 text-xs font-medium", className)}>
      <PlatformIcon id={id} className="size-5 rounded-full text-[10px]" />
      {p?.name ?? id}
    </span>
  );
}
