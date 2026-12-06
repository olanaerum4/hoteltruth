import { CalendarClock, Check } from "lucide-react";
import { PlatformIcon } from "@/components/platform-badge";

const week = [
  { day: "Mon", time: "18:00", text: "Summer drop is live – three new colors", ids: ["tiktok", "instagram", "facebook"], done: true },
  { day: "Tue", time: "09:30", text: "How we dye the fabric (full video)", ids: ["youtube"], done: true },
  { day: "Wed", time: "12:00", text: "Which color should we restock first?", ids: ["telegram", "bluesky", "mastodon"] },
  { day: "Thu", time: "08:15", text: "We're hiring a second editor", ids: ["linkedin"] },
];

/** Static, decorative product preview: a week in the queue. */
export function ProductMockup() {
  return (
    <div className="relative mx-auto w-full max-w-xl">
      <div className="overflow-hidden rounded-2xl border bg-white shadow-[0_30px_60px_-30px_rgb(17_17_20/0.35)]">
        <div className="flex items-center justify-between border-b px-5 py-3.5">
          <span className="text-sm font-semibold">This week</span>
          <span className="flex items-center gap-1.5 text-xs text-slate-500">
            <CalendarClock className="size-3.5" /> 4 posts · 8 deliveries
          </span>
        </div>
        <ul className="divide-y">
          {week.map((p) => (
            <li key={p.day} className="grid grid-cols-[48px_1fr_auto] items-center gap-4 px-5 py-4">
              <span className="text-center leading-tight">
                <span className="block text-[11px] text-slate-400 uppercase">{p.day}</span>
                <span className="text-sm font-medium tabular-nums">{p.time}</span>
              </span>
              <span className="min-w-0">
                <span className="block truncate text-sm text-slate-800">{p.text}</span>
                <span className="mt-1.5 flex gap-1">
                  {p.ids.map((id) => (
                    <PlatformIcon key={id} id={id} className="size-5 rounded" />
                  ))}
                </span>
              </span>
              {p.done ? (
                <span className="flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
                  <Check className="size-3" /> Posted
                </span>
              ) : (
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">Scheduled</span>
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
