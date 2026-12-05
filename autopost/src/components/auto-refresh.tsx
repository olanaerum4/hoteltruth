"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

/** Re-fetches server data periodically so scheduled posts flip to "Publisert" live. */
export function AutoRefresh({ ms = 15000 }: { ms?: number }) {
  const router = useRouter();
  useEffect(() => {
    const t = setInterval(() => router.refresh(), ms);
    return () => clearInterval(t);
  }, [router, ms]);
  return null;
}
