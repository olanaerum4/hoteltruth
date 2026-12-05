import { getPlatform } from "@/lib/platforms";
import { cn } from "@/lib/utils";

export function PlatformBadge({ id, className }: { id: string; className?: string }) {
  const p = getPlatform(id);
  return (
    <span className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium", p?.color ?? "bg-muted", className)}>
      {p?.name ?? id}
    </span>
  );
}
