import { cn } from "@/lib/utils";

const MAP: Record<string, { label: string; className: string; dot: string }> = {
  DRAFT: { label: "Draft", className: "bg-slate-100 text-slate-700", dot: "bg-slate-400" },
  SCHEDULED: { label: "Scheduled", className: "bg-sky-50 text-sky-700", dot: "bg-sky-500" },
  PUBLISHING: { label: "Publishing…", className: "bg-amber-50 text-amber-700", dot: "bg-amber-500 animate-pulse" },
  PUBLISHED: { label: "Published", className: "bg-emerald-50 text-emerald-700", dot: "bg-emerald-500" },
  PARTIAL: { label: "Partially published", className: "bg-amber-50 text-amber-700", dot: "bg-amber-500" },
  FAILED: { label: "Failed", className: "bg-rose-50 text-rose-700", dot: "bg-rose-500" },
  PENDING: { label: "Pending", className: "bg-slate-100 text-slate-700", dot: "bg-slate-400" },
};

export function StatusBadge({ status }: { status: string }) {
  const s = MAP[status] ?? { label: status, className: "bg-muted", dot: "bg-slate-400" };
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium", s.className)}>
      <span className={cn("size-1.5 rounded-full", s.dot)} />
      {s.label}
    </span>
  );
}
