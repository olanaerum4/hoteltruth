import Link from "next/link";
import { CheckCircle2 } from "lucide-react";
import { Logo } from "@/components/logo";
import { PlatformIcon } from "@/components/platform-badge";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <div className="flex flex-col px-6 py-8 sm:px-12">
        <Logo />
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">{children}</div>
        <nav className="text-muted-foreground flex gap-5 text-xs">
          <Link href="/privacy" className="hover:text-foreground">Privacy</Link>
          <Link href="/terms" className="hover:text-foreground">Terms</Link>
        </nav>
      </div>
      <aside className="bg-brand relative hidden overflow-hidden lg:flex lg:flex-col lg:justify-center lg:p-16">
        <div className="bg-grid pointer-events-none absolute inset-0 opacity-30" />
        <div className="relative max-w-md text-white">
          <h2 className="text-4xl leading-tight font-bold">Schedule once. Publish everywhere.</h2>
          <ul className="mt-8 space-y-3 text-white/90">
            {["One upload for every platform", "Posts go out on time, automatically", "Live status with links to every post"].map((t) => (
              <li key={t} className="flex items-center gap-3">
                <CheckCircle2 className="size-5 shrink-0" /> {t}
              </li>
            ))}
          </ul>
          <div className="mt-10 flex flex-wrap gap-2">
            {["tiktok", "instagram", "youtube", "facebook", "x", "linkedin", "discord", "telegram"].map((id) => (
              <PlatformIcon key={id} id={id} className="size-9 rounded-xl text-sm ring-2 ring-white/40" />
            ))}
          </div>
        </div>
      </aside>
    </main>
  );
}
