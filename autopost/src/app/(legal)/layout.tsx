import { Logo } from "@/components/logo";

export default function LegalLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="mx-auto w-full max-w-2xl flex-1 px-6 py-10 md:py-16">
      <Logo className="mb-12" />
      <article className="space-y-4 text-[15px] leading-relaxed text-slate-700 [&_h1]:text-4xl [&_h1]:font-bold [&_h1]:text-slate-900 [&_h2]:pt-6 [&_h2]:text-xl [&_h2]:font-semibold [&_h2]:text-slate-900 [&_ul]:list-disc [&_ul]:space-y-1.5 [&_ul]:pl-5 [&_a]:font-medium [&_a]:text-slate-900 [&_a]:underline [&_a]:underline-offset-2 [&_code]:rounded [&_code]:bg-slate-100 [&_code]:px-1 [&_code]:text-[13px]">
        {children}
      </article>
    </main>
  );
}
