"use client";

import Link from "next/link";
import { useEffect } from "react";
import { RefreshCw } from "lucide-react";
import { LogoMark } from "@/components/logo";
import { Button } from "@/components/ui/button";

/** Friendly fallback for unexpected errors (replaces Next's generic "This page couldn't load"). */
export default function ErrorPage({ error }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 px-6 text-center">
      <LogoMark className="size-12" />
      <div>
        <h1 className="text-3xl font-semibold">Something went wrong</h1>
        <p className="text-muted-foreground mx-auto mt-2 max-w-md">
          This usually fixes itself with a reload – Postkite may have just been updated. If it keeps happening, let us know.
        </p>
        {error.digest && <p className="text-muted-foreground/70 mt-3 font-mono text-xs">Error ID: {error.digest}</p>}
      </div>
      <div className="flex gap-2">
        <Button onClick={() => window.location.reload()}>
          <RefreshCw /> Reload page
        </Button>
        <Button asChild variant="outline">
          <Link href="/">Go home</Link>
        </Button>
      </div>
    </main>
  );
}
