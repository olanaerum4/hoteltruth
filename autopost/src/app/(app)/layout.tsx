import Link from "next/link";
import { Rocket } from "lucide-react";
import { requireUser } from "@/lib/auth";
import { AppNav } from "@/components/app-nav";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await requireUser();
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="bg-card flex items-center gap-4 border-b p-3 md:w-56 md:flex-col md:items-stretch md:border-r md:border-b-0 md:p-4">
        <Link href="/dashboard" className="flex items-center gap-2 px-3 py-2 font-semibold">
          <Rocket className="size-5" /> <span className="hidden sm:inline">AutoPost</span>
        </Link>
        <AppNav email={user.email} />
      </aside>
      <main className="flex-1 p-4 md:p-8">
        <div className="mx-auto max-w-5xl">{children}</div>
      </main>
    </div>
  );
}
