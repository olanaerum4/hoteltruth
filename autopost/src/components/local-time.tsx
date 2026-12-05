"use client";

import { useSyncExternalStore } from "react";

// Shared ticking clock (updates every 30s) so relative times stay fresh and render stays pure.
let now = 0;
const listeners = new Set<() => void>();
let timer: ReturnType<typeof setInterval> | undefined;
function subscribe(cb: () => void) {
  listeners.add(cb);
  if (!timer) {
    now = Date.now();
    timer = setInterval(() => {
      now = Date.now();
      listeners.forEach((l) => l());
    }, 30_000);
  }
  return () => {
    listeners.delete(cb);
    if (listeners.size === 0) {
      clearInterval(timer);
      timer = undefined;
    }
  };
}
const getNow = () => now || (now = Date.now());
const getServerNow = () => 0;

/** Renders a date in the viewer's own timezone (server renders ISO as fallback). */
export function LocalTime({ iso, relative = false }: { iso: string | Date | null; relative?: boolean }) {
  const current = useSyncExternalStore(subscribe, getNow, getServerNow);
  if (!iso) return <span>—</span>;
  const d = new Date(iso);
  if (!current) return <time dateTime={d.toISOString()}>{d.toISOString().slice(0, 16).replace("T", " ")}</time>;
  const abs = d.toLocaleString("nb-NO", { dateStyle: "medium", timeStyle: "short" });
  if (!relative) return <time dateTime={d.toISOString()}>{abs}</time>;
  const diffMin = Math.round((d.getTime() - current) / 60000);
  const rtf = new Intl.RelativeTimeFormat("nb-NO", { numeric: "auto" });
  const rel =
    Math.abs(diffMin) < 60
      ? rtf.format(diffMin, "minute")
      : Math.abs(diffMin) < 60 * 48
        ? rtf.format(Math.round(diffMin / 60), "hour")
        : rtf.format(Math.round(diffMin / 1440), "day");
  return (
    <time dateTime={d.toISOString()} title={abs}>
      {abs} <span className="text-muted-foreground">({rel})</span>
    </time>
  );
}
