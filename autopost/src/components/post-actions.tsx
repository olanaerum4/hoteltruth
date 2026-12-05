"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Send, Trash2, RotateCw, Loader2 } from "lucide-react";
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
      if (!res.ok) setError((await res.json().catch(() => ({}))).error ?? "Something went wrong");
      router.refresh();
    });
  };

  const canPublish = ["DRAFT", "SCHEDULED"].includes(status);
  const canRetry = ["FAILED", "PARTIAL"].includes(status);

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {canPublish && (
        <Button size="sm" variant="outline" disabled={pending} onClick={() => call(`/api/posts/${id}/publish`, "POST")}>
          {pending ? <Loader2 className="animate-spin" /> : <Send />} Publish now
        </Button>
      )}
      {canRetry && (
        <Button size="sm" variant="outline" disabled={pending} onClick={() => call(`/api/posts/${id}/publish`, "POST")}>
          {pending ? <Loader2 className="animate-spin" /> : <RotateCw />} Retry failed
        </Button>
      )}
      <Button
        size="sm"
        variant="ghost"
        className="text-muted-foreground hover:text-rose-600"
        disabled={pending || status === "PUBLISHING"}
        onClick={() => call(`/api/posts/${id}`, "DELETE", "Delete this post? (It won't be removed from the platforms.)")}
      >
        <Trash2 /> Delete
      </Button>
      {error && <span className="text-xs text-rose-600">{error}</span>}
    </div>
  );
}
