import { Badge } from "@/components/ui/badge";

const MAP: Record<string, { label: string; variant: "secondary" | "info" | "warning" | "success" | "destructive" }> = {
  DRAFT: { label: "Utkast", variant: "secondary" },
  SCHEDULED: { label: "Planlagt", variant: "info" },
  PUBLISHING: { label: "Publiserer…", variant: "warning" },
  PUBLISHED: { label: "Publisert", variant: "success" },
  PARTIAL: { label: "Delvis publisert", variant: "warning" },
  FAILED: { label: "Feilet", variant: "destructive" },
  PENDING: { label: "Venter", variant: "secondary" },
};

export function StatusBadge({ status }: { status: string }) {
  const s = MAP[status] ?? { label: status, variant: "secondary" as const };
  return <Badge variant={s.variant}>{s.label}</Badge>;
}
