import { requireUser } from "@/lib/auth";
import { AppNav } from "@/components/app-nav";
import { Logo } from "@/components/logo";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await requireUser();
  return (
    <div className="flex min-h-screen flex-col bg-slate-50/50 md:flex-row">
      <aside className="sticky top-0 z-20 flex items-center gap-4 border-b bg-white px-4 py-3 md:h-screen md:w-64 md:flex-col md:items-stretch md:gap-8 md:border-r md:border-b-0 md:p-5">
        <Logo href="/dashboard" className="md:px-1" />
        <AppNav email={user.email} name={user.name} />
      </aside>
      <main className="flex-1 px-4 py-6 md:px-10 md:py-10">
        <div className="mx-auto max-w-5xl">{children}</div>
      </main>
    </div>
  );
}
