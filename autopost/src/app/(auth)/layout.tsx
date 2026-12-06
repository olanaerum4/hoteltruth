import Link from "next/link";
import { Logo } from "@/components/logo";
import { PlatformIcon } from "@/components/platform-badge";

const queue = [
  { id: "tiktok", time: "Today, 18:00", text: "Behind the scenes from the shoot" },
  { id: "instagram", time: "Today, 18:00", text: "Behind the scenes from the shoot" },
  { id: "youtube", time: "Tomorrow, 09:30", text: "Full studio tour – 12 min" },
  { id: "linkedin", time: "Thu, 08:15", text: "We're hiring a second editor" },
];

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="grid min-h-screen lg:grid-cols-[1fr_1.1fr]">
      <div className="flex flex-col px-6 py-8 sm:px-12">
        <Logo />
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">{children}</div>
        <nav className="text-muted-foreground flex gap-5 text-xs">
          <Link href="/privacy" className="hover:text-foreground">Privacy</Link>
          <Link href="/terms" className="hover:text-foreground">Terms</Link>
        </nav>
      </div>
      <aside className="hidden bg-[#111114] p-16 text-white lg:flex lg:flex-col lg:justify-center">
        <div className="max-w-md">
          <p className="text-sm text-white/50">Up next</p>
          <ul className="mt-4 divide-y divide-white/10 border-y border-white/10">
            {queue.map((q, i) => (
              <li key={i} className="flex items-center gap-4 py-4">
                <PlatformIcon id={q.id} className="size-9 rounded-lg" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm">{q.text}</span>
                  <span className="text-xs text-white/50">{q.time}</span>
                </span>
              </li>
            ))}
          </ul>
          <h2 className="mt-12 text-3xl leading-tight font-semibold">
            Write it once.
            <br />
            <span className="text-white/50">It goes out everywhere, on time.</span>
          </h2>
        </div>
      </aside>
    </main>
  );
}
