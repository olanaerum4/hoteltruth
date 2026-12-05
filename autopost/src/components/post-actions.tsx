"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Send, Trash2, RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";

export function PostActions({ id, status }: { id: string; status: string }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const call = (url: string, method: string, confirmMsg?: string) => {
    if (confirmMsg && !confirm(confirmMsg)) return;
    setError(null);
    start(async () => {
      const res = await fetch(url, { method });
      if (!res.ok) setError((await res.json().catch(() => ({}))).error ?? "Noe gikk galt");
      router.refresh();
    });
  };

  const canPublish = ["DRAFT", "SCHEDULED"].includes(status);
  const canRetry = ["FAILED", "PARTIAL"].includes(status);

  return (
    <div className="flex flex-wrap items-center gap-2">
      {canPublish && (
        <Button size="sm" variant="outline" disabled={pending} onClick={() => call(`/api/posts/${id}/publish`, "POST")}>
          <Send /> Publiser nå
        </Button>
      )}
      {canRetry && (
        <Button size="sm" variant="outline" disabled={pending} onClick={() => call(`/api/posts/${id}/publish`, "POST")}>
          <RotateCw /> Prøv igjen
        </Button>
      )}
      <Button
        size="sm"
        variant="ghost"
        disabled={pending || status === "PUBLISHING"}
        onClick={() => call(`/api/posts/${id}`, "DELETE", "Slette posten? (Den slettes ikke fra plattformene)")}
      >
        <Trash2 /> Slett
      </Button>
      {error && <span className="text-destructive text-xs">{error}</span>}
    </div>
  );
}
