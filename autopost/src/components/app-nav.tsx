"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LayoutDashboard, PlusCircle, Plug, LogOut } from "lucide-react";
import { signOut } from "next-auth/react";
import { cn } from "@/lib/utils";

const links = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/posts/new", label: "Ny post", icon: PlusCircle },
  { href: "/accounts", label: "Kontoer", icon: Plug },
];

export function AppNav({ email }: { email?: string | null }) {
  const pathname = usePathname();
  return (
    <nav className="flex flex-1 flex-col gap-1 md:flex-none">
      <div className="flex gap-1 md:flex-col">
        {links.map(({ href, label, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            className={cn(
              "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors hover:bg-accent",
              pathname.startsWith(href) && "bg-accent"
            )}
          >
            <Icon className="size-4" /> <span className="hidden sm:inline">{label}</span>
          </Link>
        ))}
      </div>
      <div className="mt-auto hidden pt-6 md:block">
        <p className="text-muted-foreground truncate px-3 pb-2 text-xs">{email}</p>
        <button
          onClick={() => signOut({ callbackUrl: "/login" })}
          className="hover:bg-accent flex w-full cursor-pointer items-center gap-2 rounded-md px-3 py-2 text-sm"
        >
          <LogOut className="size-4" /> Logg ut
        </button>
      </div>
    </nav>
  );
}
