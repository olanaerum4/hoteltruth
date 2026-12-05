import Link from "next/link";
import { Rocket } from "lucide-react";

export default function LegalLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="mx-auto w-full max-w-2xl flex-1 p-6 md:p-10">
      <Link href="/" className="mb-8 flex items-center gap-2 font-semibold">
        <Rocket className="size-5" /> AutoPost
      </Link>
      <article className="space-y-4 text-sm leading-relaxed [&_h1]:text-2xl [&_h1]:font-semibold [&_h2]:pt-4 [&_h2]:text-lg [&_h2]:font-semibold [&_ul]:list-disc [&_ul]:pl-5">
        {children}
      </article>
    </main>
  );
}
