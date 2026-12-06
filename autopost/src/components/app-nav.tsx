"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LayoutDashboard, Plug, LogOut, Plus, Settings } from "lucide-react";
import { signOut } from "next-auth/react";
import { cn } from "@/lib/utils";

const links = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/accounts", label: "Accounts", icon: Plug },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppNav({ email, name }: { email?: string | null; name?: string | null }) {
  const pathname = usePathname();
  const initials = (name || email || "?").slice(0, 1).toUpperCase();
  return (
    <nav className="flex flex-1 items-center gap-2 md:flex-col md:items-stretch md:gap-1">
      <Link
        href="/posts/new"
        className="bg-brand mb-0 flex items-center justify-center gap-2 rounded-xl px-3 py-2.5 text-sm font-semibold text-white transition-opacity hover:opacity-95 md:mb-4"
      >
        <Plus className="size-4" /> <span className="hidden sm:inline">New post</span>
      </Link>
      {links.map(({ href, label, icon: Icon }) => {
        const active = pathname.startsWith(href);
        return (
          <Link
            key={href}
            href={href}
            className={cn(
              "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
              active ? "bg-slate-100 text-slate-900" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            )}
          >
            <Icon className="size-4" /> <span className="hidden sm:inline">{label}</span>
          </Link>
        );
      })}
      <div className="mt-auto hidden md:block">
        <div className="flex items-center gap-3 rounded-xl border bg-slate-50/70 p-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-slate-200 text-sm font-semibold text-slate-700">
            {initials}
          </span>
          <div className="min-w-0 flex-1">
            {name && <p className="truncate text-sm font-medium">{name}</p>}
            <p className="text-muted-foreground truncate text-xs">{email}</p>
          </div>
          <button
            onClick={() => signOut({ callbackUrl: "/login" })}
            title="Sign out"
            className="text-muted-foreground hover:text-foreground cursor-pointer rounded-md p-1.5 hover:bg-white"
          >
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
      <button
        onClick={() => signOut({ callbackUrl: "/login" })}
        title="Sign out"
        className="text-muted-foreground ml-auto cursor-pointer rounded-md p-2 hover:bg-slate-100 md:hidden"
      >
        <LogOut className="size-4" />
      </button>
    </nav>
  );
}
