import Link from "next/link";
import {
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Layers,
  RefreshCw,
  ShieldCheck,
  Puzzle,
  Upload,
  MousePointerClick,
  Send,
  Sparkles,
} from "lucide-react";
import { getSession } from "@/lib/auth";
import { platforms } from "@/lib/platforms";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/logo";
import { PlatformIcon } from "@/components/platform-badge";
import { ProductMockup } from "@/components/landing/product-mockup";

const features = [
  {
    icon: Layers,
    title: "One upload, every platform",
    body: "Drop in a video or image once. AutoPost formats the request for each network – no more re-uploading the same clip six times.",
  },
  {
    icon: CalendarClock,
    title: "Schedule to the minute",
    body: "Pick a time in your own timezone, or use quick picks like “Tomorrow 18:00”. Posts go out automatically, even when you're offline.",
  },
  {
    icon: CheckCircle2,
    title: "Catches problems before they post",
    body: "Caption limits, video-only networks, JPEG rules – every platform's requirements are checked while you write.",
  },
  {
    icon: RefreshCw,
    title: "Live status & automatic retries",
    body: "See exactly what's published where, with direct links. Temporary errors are retried automatically with backoff.",
  },
  {
    icon: ShieldCheck,
    title: "Secure by default",
    body: "Official OAuth sign-in for every network. Access tokens are encrypted at rest and refreshed for you.",
  },
  {
    icon: Puzzle,
    title: "Built to grow",
    body: "Every platform is a small, self-contained module. Adding the next network takes one file.",
  },
];

const steps = [
  { icon: Upload, title: "Upload", body: "Add your video or image and write a caption." },
  { icon: MousePointerClick, title: "Pick platforms & time", body: "Choose where it goes and when – or publish right now." },
  { icon: Send, title: "Relax", body: "AutoPost publishes everywhere and reports back with links." },
];

export default async function LandingPage() {
  const session = await getSession();
  const signedIn = !!session?.user;

  return (
    <div className="flex min-h-screen flex-col bg-white">
      {/* Nav */}
      <header className="sticky top-0 z-30 border-b border-transparent bg-white/80 backdrop-blur-md supports-[backdrop-filter]:bg-white/70">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <Logo />
          <nav className="text-muted-foreground hidden items-center gap-8 text-sm font-medium md:flex">
            <a href="#features" className="hover:text-foreground transition-colors">Features</a>
            <a href="#how" className="hover:text-foreground transition-colors">How it works</a>
            <a href="#platforms" className="hover:text-foreground transition-colors">Platforms</a>
          </nav>
          <div className="flex items-center gap-2">
            {signedIn ? (
              <Button asChild className="rounded-full">
                <Link href="/dashboard">Open dashboard <ArrowRight /></Link>
              </Button>
            ) : (
              <>
                <Button asChild variant="ghost" className="rounded-full">
                  <Link href="/login">Sign in</Link>
                </Button>
                <Button asChild className="rounded-full">
                  <Link href="/register">Get started</Link>
                </Button>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="bg-grid pointer-events-none absolute inset-0 [mask-image:radial-gradient(ellipse_at_top,black_30%,transparent_70%)]" />
        <div className="pointer-events-none absolute -top-40 left-1/2 h-[520px] w-[900px] -translate-x-1/2 rounded-full bg-gradient-to-r from-pink-200/50 via-rose-100/40 to-orange-200/50 blur-3xl" />
        <div className="relative mx-auto grid max-w-6xl items-center gap-16 px-6 pt-16 pb-24 md:pt-24 lg:grid-cols-[1.05fr_1fr]">
          <div className="flex flex-col items-start gap-6">
            <span className="inline-flex items-center gap-2 rounded-full border border-pink-200 bg-pink-50 px-3 py-1 text-xs font-semibold text-pink-700">
              <Sparkles className="size-3.5" /> Schedule once. Publish everywhere.
            </span>
            <h1 className="text-5xl leading-[1.05] font-extrabold md:text-6xl">
              Your content on <span className="text-brand">every platform</span>, right on time.
            </h1>
            <p className="text-muted-foreground max-w-lg text-lg leading-relaxed">
              Upload a video or image, write one caption, pick your channels and a time. AutoPost publishes to TikTok,
              Instagram, YouTube and more – automatically.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <Button asChild size="lg" className="bg-brand h-12 rounded-full px-7 text-base shadow-lg shadow-pink-500/25 hover:opacity-95">
                <Link href={signedIn ? "/posts/new" : "/register"}>
                  {signedIn ? "Create a post" : "Start for free"} <ArrowRight />
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline" className="h-12 rounded-full px-7 text-base">
                <a href="#how">See how it works</a>
              </Button>
            </div>
            <div className="text-muted-foreground flex flex-wrap items-center gap-x-5 gap-y-2 pt-2 text-sm">
              {["10 platforms", "Automatic retries", "Encrypted tokens"].map((t) => (
                <span key={t} className="flex items-center gap-1.5">
                  <CheckCircle2 className="size-4 text-emerald-500" /> {t}
                </span>
              ))}
            </div>
          </div>
          <ProductMockup />
        </div>
      </section>

      {/* Platforms */}
      <section id="platforms" className="border-y bg-slate-50/60">
        <div className="mx-auto max-w-6xl px-6 py-12">
          <p className="text-muted-foreground mb-6 text-center text-sm font-medium">Publish to the platforms your audience actually uses</p>
          <div className="flex flex-wrap justify-center gap-3">
            {platforms.map((p) => (
              <span key={p.id} className="shadow-soft flex items-center gap-2 rounded-full border bg-white py-1.5 pr-4 pl-1.5 text-sm font-medium">
                <PlatformIcon id={p.id} className="size-7 rounded-full" />
                {p.name}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="mx-auto max-w-6xl px-6 py-24">
        <div className="mx-auto mb-14 max-w-2xl text-center">
          <h2 className="text-3xl font-bold md:text-4xl">Everything you need to post consistently</h2>
          <p className="text-muted-foreground mt-4 text-lg">Less copy-pasting between apps. More time making things.</p>
        </div>
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((f) => (
            <div key={f.title} className="group shadow-soft rounded-2xl border bg-white p-6 transition-all hover:-translate-y-0.5 hover:shadow-lift">
              <div className="mb-4 flex size-11 items-center justify-center rounded-xl bg-gradient-to-br from-pink-50 to-orange-50 text-pink-600 ring-1 ring-pink-100">
                <f.icon className="size-5" />
              </div>
              <h3 className="mb-2 text-lg font-semibold">{f.title}</h3>
              <p className="text-muted-foreground text-sm leading-relaxed">{f.body}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How it works */}
      <section id="how" className="bg-gradient-to-b from-white to-pink-50/40">
        <div className="mx-auto max-w-6xl px-6 py-24">
          <div className="mx-auto mb-14 max-w-2xl text-center">
            <h2 className="text-3xl font-bold md:text-4xl">From idea to everywhere in three steps</h2>
          </div>
          <div className="grid gap-6 md:grid-cols-3">
            {steps.map((s, i) => (
              <div key={s.title} className="relative rounded-2xl border bg-white p-7 shadow-soft">
                <span className="text-brand absolute top-5 right-6 font-[family-name:var(--font-display)] text-5xl font-extrabold opacity-20">
                  {i + 1}
                </span>
                <div className="bg-brand mb-5 flex size-12 items-center justify-center rounded-xl text-white shadow-md shadow-pink-500/20">
                  <s.icon className="size-5" />
                </div>
                <h3 className="mb-2 text-lg font-semibold">{s.title}</h3>
                <p className="text-muted-foreground text-sm leading-relaxed">{s.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="mx-auto w-full max-w-6xl px-6 py-24">
        <div className="bg-brand relative overflow-hidden rounded-3xl px-8 py-16 text-center text-white shadow-xl shadow-pink-500/20 md:px-16">
          <div className="bg-grid pointer-events-none absolute inset-0 opacity-30 [mask-image:radial-gradient(ellipse_at_center,black,transparent_75%)]" />
          <h2 className="relative text-3xl font-bold md:text-4xl">Ready to post less and reach more?</h2>
          <p className="relative mx-auto mt-4 max-w-xl text-lg text-white/85">
            Set up your first scheduled post in under a minute.
          </p>
          <Button asChild size="lg" className="relative mt-8 h-12 rounded-full bg-white px-8 text-base text-pink-700 hover:bg-white/90">
            <Link href={signedIn ? "/posts/new" : "/register"}>
              {signedIn ? "Create a post" : "Get started"} <ArrowRight />
            </Link>
          </Button>
        </div>
      </section>

      <footer className="mt-auto border-t">
        <div className="text-muted-foreground mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-6 py-8 text-sm sm:flex-row">
          <Logo />
          <div className="flex gap-6">
            <Link href="/privacy" className="hover:text-foreground">Privacy</Link>
            <Link href="/terms" className="hover:text-foreground">Terms</Link>
          </div>
          <span>© {new Date().getFullYear()} AutoPost</span>
        </div>
      </footer>
    </div>
  );
}
