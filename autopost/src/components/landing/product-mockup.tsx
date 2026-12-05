import { CalendarClock, CheckCircle2, ImageIcon, Sparkles } from "lucide-react";
import { PlatformIcon } from "@/components/platform-badge";

/** Static, purely decorative product preview for the landing page. */
export function ProductMockup() {
  return (
    <div className="relative mx-auto w-full max-w-xl">
      <div className="bg-brand absolute -inset-6 -z-10 rounded-[2.5rem] opacity-20 blur-3xl" />

      {/* Composer card */}
      <div className="shadow-lift rounded-2xl border bg-white p-5">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Sparkles className="size-4 text-pink-500" /> New post
          </div>
          <div className="flex gap-1.5">
            <span className="size-2.5 rounded-full bg-slate-200" />
            <span className="size-2.5 rounded-full bg-slate-200" />
            <span className="size-2.5 rounded-full bg-slate-200" />
          </div>
        </div>

        <div className="grid grid-cols-[120px_1fr] gap-4">
          <div className="relative aspect-[9/14] overflow-hidden rounded-xl bg-gradient-to-br from-fuchsia-400 via-rose-400 to-amber-300">
            <div className="absolute inset-x-3 bottom-3 space-y-1.5">
              <div className="h-1.5 w-3/4 rounded-full bg-white/80" />
              <div className="h-1.5 w-1/2 rounded-full bg-white/60" />
            </div>
            <span className="absolute top-2 left-2 rounded-md bg-black/40 px-1.5 py-0.5 text-[10px] font-medium text-white">0:24</span>
          </div>
          <div className="flex flex-col gap-3">
            <div className="rounded-lg border bg-slate-50/60 p-3 text-[13px] leading-relaxed text-slate-700">
              Our summer drop is here ☀️ Three new colors, limited run. Which one is your favorite? #newdrop #summer
            </div>
            <div className="flex flex-wrap gap-1.5">
              {["tiktok", "instagram", "youtube", "facebook", "x", "linkedin"].map((id) => (
                <PlatformIcon key={id} id={id} className="size-7 rounded-lg" />
              ))}
            </div>
            <div className="mt-auto flex items-center justify-between rounded-lg border px-3 py-2 text-xs">
              <span className="flex items-center gap-1.5 text-slate-600">
                <CalendarClock className="size-3.5" /> Tomorrow · 18:00
              </span>
              <span className="bg-brand rounded-md px-2.5 py-1 font-semibold text-white">Schedule</span>
            </div>
          </div>
        </div>
      </div>

      {/* Floating status toasts */}
      <div className="shadow-soft absolute -right-4 -bottom-20 hidden w-56 rounded-xl border bg-white p-3 sm:block">
        {[
          ["tiktok", "Published to TikTok"],
          ["instagram", "Published to Instagram"],
          ["youtube", "Published to YouTube"],
        ].map(([id, label]) => (
          <div key={id} className="flex items-center gap-2 py-1 text-xs">
            <PlatformIcon id={id} className="size-5 rounded-md text-[9px]" />
            <span className="flex-1 font-medium">{label}</span>
            <CheckCircle2 className="size-3.5 text-emerald-500" />
          </div>
        ))}
      </div>
      <div className="shadow-soft absolute -top-5 -left-6 hidden items-center gap-2 rounded-xl border bg-white px-3 py-2 text-xs font-medium sm:flex">
        <span className="flex size-6 items-center justify-center rounded-md bg-pink-50 text-pink-600">
          <ImageIcon className="size-3.5" />
        </span>
        summer-drop.mp4 · uploaded
      </div>
    </div>
  );
}
