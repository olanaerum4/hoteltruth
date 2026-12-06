import Link from "next/link";
import { ArrowRight, Check, Minus } from "lucide-react";
import { getSession } from "@/lib/auth";
import { platforms } from "@/lib/platforms";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/logo";
import { PlatformIcon, PlatformLogo } from "@/components/platform-badge";
import { ProductMockup } from "@/components/landing/product-mockup";

const details = [
  {
    title: "Checks every platform's rules while you type",
    body: "Instagram wants JPEG, YouTube won't take a photo, X stops at 280 characters. You see it in the composer – not as an error an hour later.",
  },
  {
    title: "Goes out even when your laptop is closed",
    body: "Scheduling runs on the server every minute. Pick “Tomorrow 18:00” and forget about it.",
  },
  {
    title: "Tells you exactly what happened",
    body: "Every post gets a delivery list with a direct link per platform. Temporary failures are retried three times before anything is marked failed.",
  },
  {
    title: "Your logins stay yours",
    body: "Accounts connect through each network's own sign-in. Tokens are encrypted with AES-256 and refreshed automatically.",
  },
];

const steps = [
  ["Upload", "Drop in a video or image and write your caption."],
  ["Choose", "Tick the platforms and pick a time – or post right away."],
  ["Done", "Postkite publishes and links you to every live post."],
];

function Cell({ ok }: { ok: boolean }) {
  return ok ? <Check className="mx-auto size-4 text-slate-900" /> : <Minus className="mx-auto size-4 text-slate-300" />;
}

export default async function LandingPage({ searchParams }: PageProps<"/">) {
  const { deleted } = await searchParams;
  const session = await getSession();
  const signedIn = !!session?.user;
  const cta = signedIn ? { href: "/posts/new", label: "Create a post" } : { href: "/register", label: "Start for free" };

  return (
    <div className="flex min-h-screen flex-col bg-white text-slate-900">
      <header className="sticky top-0 z-30 border-b border-slate-100 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <Logo />
          <nav className="hidden items-center gap-8 text-sm text-slate-600 md:flex">
            <a href="#platforms" className="hover:text-slate-900">Platforms</a>
            <a href="#how" className="hover:text-slate-900">How it works</a>
          </nav>
          <div className="flex items-center gap-1">
            {signedIn ? (
              <Button asChild size="sm" className="rounded-lg bg-slate-900 hover:bg-slate-800">
                <Link href="/dashboard">Dashboard</Link>
              </Button>
            ) : (
              <>
                <Button asChild variant="ghost" size="sm">
                  <Link href="/login">Sign in</Link>
                </Button>
                <Button asChild size="sm" className="rounded-lg bg-slate-900 hover:bg-slate-800">
                  <Link href="/register">Sign up</Link>
                </Button>
              </>
            )}
          </div>
        </div>
      </header>

      {deleted === "1" && (
        <p className="border-b border-emerald-100 bg-emerald-50 px-6 py-3 text-center text-sm text-emerald-800">
          Your account and all its data have been deleted. Thanks for trying Postkite.
        </p>
      )}

      {/* Hero */}
      <section className="mx-auto grid w-full max-w-6xl items-center gap-14 px-6 pt-16 pb-20 md:pt-24 lg:grid-cols-[1fr_1.05fr]">
        <div>
          <h1 className="text-[44px] leading-[1.02] font-semibold md:text-[64px]">
            Write it once.
            <br />
            Post it <span className="text-brand">everywhere.</span>
          </h1>
          <p className="mt-6 max-w-md text-lg leading-relaxed text-slate-600">
            Upload a video or photo, write the caption, pick a time. Postkite publishes it to TikTok, Instagram, YouTube and
            six other networks for you.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Button asChild size="lg" className="h-12 rounded-lg px-6 text-base">
              <Link href={cta.href}>{cta.label} <ArrowRight /></Link>
            </Button>
            <a href="#how" className="px-3 text-sm font-medium text-slate-600 underline-offset-4 hover:text-slate-900 hover:underline">
              How it works
            </a>
          </div>
          <div className="mt-12 flex items-center gap-5 text-slate-400">
            {["tiktok", "instagram", "youtube", "facebook", "linkedin", "discord"].map((id) => (
              <PlatformLogo key={id} id={id} mono className="size-5" />
            ))}
            <span className="text-xs">+3 more</span>
          </div>
        </div>
        <ProductMockup />
      </section>

      {/* Details */}
      <section className="border-t border-slate-100">
        <div className="mx-auto grid max-w-6xl gap-12 px-6 py-24 lg:grid-cols-[1fr_1.6fr]">
          <h2 className="max-w-sm text-3xl leading-tight font-semibold md:text-4xl">
            The boring parts of posting, handled.
          </h2>
          <div className="grid gap-x-10 gap-y-10 sm:grid-cols-2">
            {details.map((d) => (
              <div key={d.title} className="border-t border-slate-900 pt-5">
                <h3 className="text-lg leading-snug font-semibold">{d.title}</h3>
                <p className="mt-2 text-[15px] leading-relaxed text-slate-600">{d.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Platforms table */}
      <section id="platforms" className="bg-[#f6f5f3]">
        <div className="mx-auto max-w-6xl px-6 py-24">
          <div className="mb-10 flex flex-wrap items-end justify-between gap-4">
            <h2 className="text-3xl font-semibold md:text-4xl">Nine networks, one form</h2>
            <p className="max-w-sm text-slate-600">What each platform accepts – Postkite checks this for you before anything is sent.</p>
          </div>
          <div className="overflow-x-auto rounded-xl border bg-white">
            <table className="w-full min-w-[560px] text-sm">
              <thead>
                <tr className="border-b text-left text-xs tracking-wide text-slate-500 uppercase">
                  <th className="px-5 py-3 font-medium">Platform</th>
                  <th className="px-3 py-3 text-center font-medium">Video</th>
                  <th className="px-3 py-3 text-center font-medium">Image</th>
                  <th className="px-3 py-3 text-center font-medium">Text only</th>
                  <th className="px-5 py-3 text-right font-medium">Caption limit</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {platforms.map((p) => (
                  <tr key={p.id}>
                    <td className="px-5 py-3">
                      <span className="flex items-center gap-3 font-medium">
                        <PlatformIcon id={p.id} className="size-7 rounded-lg" /> {p.name}
                      </span>
                    </td>
                    <td className="px-3"><Cell ok={p.supports.video} /></td>
                    <td className="px-3"><Cell ok={p.supports.image} /></td>
                    <td className="px-3"><Cell ok={p.supports.text && !p.requiresMedia} /></td>
                    <td className="px-5 text-right text-slate-600 tabular-nums">{p.maxCaptionLength.toLocaleString("en-US")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* How */}
      <section id="how" className="mx-auto w-full max-w-6xl px-6 py-24">
        <h2 className="mb-12 text-3xl font-semibold md:text-4xl">How it works</h2>
        <ol className="grid gap-10 md:grid-cols-3">
          {steps.map(([title, body], i) => (
            <li key={title}>
              <span className="font-mono text-sm text-slate-400">0{i + 1}</span>
              <h3 className="mt-2 text-xl font-semibold">{title}</h3>
              <p className="mt-2 text-slate-600">{body}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* CTA */}
      <section className="mx-auto w-full max-w-6xl px-6 pb-24">
        <div className="flex flex-col items-start justify-between gap-8 rounded-2xl bg-[#111114] px-8 py-12 text-white md:flex-row md:items-center md:px-12">
          <div>
            <h2 className="text-3xl font-semibold">Your next post could already be scheduled.</h2>
            <p className="mt-2 text-white/60">Free to start. Takes about a minute.</p>
          </div>
          <Button asChild size="lg" className="h-12 shrink-0 rounded-lg px-6 text-base">
            <Link href={cta.href}>{cta.label} <ArrowRight /></Link>
          </Button>
        </div>
      </section>

      <footer className="mt-auto border-t border-slate-100">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-6 py-8 text-sm text-slate-500 sm:flex-row">
          <Logo />
          <div className="flex gap-6">
            <Link href="/privacy" className="hover:text-slate-900">Privacy</Link>
            <Link href="/terms" className="hover:text-slate-900">Terms</Link>
            <Link href="/data-deletion" className="hover:text-slate-900">Data deletion</Link>
          </div>
          <span>© {new Date().getFullYear()} Postkite</span>
        </div>
      </footer>
    </div>
  );
}
