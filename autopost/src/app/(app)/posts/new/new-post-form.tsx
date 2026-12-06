"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { upload } from "@vercel/blob/client";
import { Upload, X, Send, CalendarClock, FileText, FlaskConical, Zap, Check, Loader2, Film, ImageIcon } from "lucide-react";
import type { PlatformInfo } from "@/lib/platforms";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { PlatformIcon } from "@/components/platform-badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import type { TikTokCreatorInfo } from "@/lib/platforms/tiktok-options";
import { TikTokPanel, emptyTikTokDraft, validateTikTok, type TikTokDraft } from "./tiktok-panel";

type Mode = "now" | "schedule" | "draft";
type Props = { platforms: PlatformInfo[]; connected: string[]; storage: "blob" | "local"; demo: boolean };

function toLocalInput(d: Date) {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Local mode: multipart POST with progress via XHR. */
function uploadLocal(file: File, onProgress: (p: number) => void): Promise<string> {
  return new Promise((resolve, reject) => {
    const fd = new FormData();
    fd.append("file", file);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/upload");
    xhr.upload.onprogress = (ev) => ev.lengthComputable && onProgress(Math.round((ev.loaded / ev.total) * 100));
    xhr.onload = () => {
      const body = JSON.parse(xhr.responseText || "{}");
      if (xhr.status >= 400) reject(new Error(body.error ?? "Upload failed"));
      else resolve(body.url);
    };
    xhr.onerror = () => reject(new Error("Network error during upload"));
    xhr.send(fd);
  });
}

function Section({ title, hint, children }: { title: string; hint?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="shadow-soft rounded-2xl border bg-white p-6">
      <div className="mb-4">
        <h2 className="text-base font-semibold">{title}</h2>
        {hint && <p className="text-muted-foreground mt-0.5 text-sm">{hint}</p>}
      </div>
      {children}
    </section>
  );
}

export function NewPostForm({ platforms, connected, storage, demo }: Props) {
  const router = useRouter();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [caption, setCaption] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [mode, setMode] = useState<Mode>("schedule");
  const [when, setWhen] = useState(() => toLocalInput(new Date(Date.now() + 60 * 60 * 1000)));
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [tt, setTt] = useState<TikTokDraft>(emptyTikTokDraft);
  const [ttInfo, setTtInfo] = useState<TikTokCreatorInfo | null>(null);
  const [ttLoading, setTtLoading] = useState(false);
  const [ttError, setTtError] = useState<string | null>(null);
  const [videoSeconds, setVideoSeconds] = useState<number | null>(null);
  const tiktokOn = selected.includes("tiktok");
  const ttFetched = useRef(false);

  // TikTok requires creator info (nickname, allowed privacy levels, limits) to be shown before posting.
  useEffect(() => {
    if (!tiktokOn || ttFetched.current || !connected.includes("tiktok")) return;
    ttFetched.current = true;
    setTtLoading(true);
    fetch("/api/platforms/tiktok/creator-info")
      .then(async (r) => {
        const body = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(body.error ?? "Could not load TikTok account info");
        setTtInfo(body);
      })
      .catch((e: Error) => setTtError(e.message))
      .finally(() => setTtLoading(false));
  }, [tiktokOn, connected]);

  const mediaKind = file ? (file.type.startsWith("video/") ? "video" : "image") : null;

  function pickFile(f: File | null | undefined) {
    if (!f) return;
    if (!f.type.startsWith("image/") && !f.type.startsWith("video/")) return setError("Please choose an image or a video");
    if (preview) URL.revokeObjectURL(preview);
    const url = URL.createObjectURL(f);
    setFile(f);
    setPreview(url);
    setVideoSeconds(null);
    if (f.type.startsWith("video/")) {
      // Read the length so TikTok's max duration can be enforced before uploading.
      const v = document.createElement("video");
      v.preload = "metadata";
      v.onloadedmetadata = () => setVideoSeconds(Number.isFinite(v.duration) ? v.duration : null);
      v.src = url;
    }
    setError(null);
  }

  function clearFile() {
    if (preview) URL.revokeObjectURL(preview);
    setFile(null);
    setPreview(null);
    setVideoSeconds(null);
    if (fileRef.current) fileRef.current.value = "";
  }

  /** Why a platform can't take this post (null = compatible). */
  const incompatible = (p: PlatformInfo): string | null => {
    if (mediaKind && !p.supports[mediaKind]) return `No ${mediaKind === "video" ? "video" : "image"} support`;
    if (!mediaKind && p.requiresMedia) return "Needs image or video";
    return null;
  };

  const chosen = useMemo(() => platforms.filter((p) => selected.includes(p.id)), [platforms, selected]);
  const limit = chosen.length ? Math.min(...chosen.map((p) => p.maxCaptionLength)) : null;
  const tooLong = chosen.filter((p) => caption.length > p.maxCaptionLength);
  const blocked = chosen.filter((p) => incompatible(p));
  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  function quick(hoursFromNow?: number, tomorrowAt?: number) {
    const d = new Date();
    if (hoursFromNow) d.setTime(d.getTime() + hoursFromNow * 3600_000);
    if (tomorrowAt !== undefined) {
      d.setDate(d.getDate() + 1);
      d.setHours(tomorrowAt, 0, 0, 0);
    }
    setWhen(toLocalInput(d));
    setMode("schedule");
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (selected.length === 0) return setError("Select at least one platform");
    if (blocked.length) return setError(`${blocked.map((p) => p.name).join(", ")}: ${incompatible(blocked[0])}`);
    if (tooLong.length) return setError(`Caption is too long for ${tooLong.map((p) => p.name).join(", ")}`);

    if (tiktokOn && mode !== "draft") {
      const problem = validateTikTok(tt, ttInfo, mediaKind === "video" ? videoSeconds : null);
      if (problem) return setError(problem);
    }

    setProgress(0);
    try {
      let media: { url: string; mime: string; size: number } | undefined;
      if (file) {
        const url =
          storage === "blob"
            ? (
                await upload(`media/${file.name}`, file, {
                  access: "public",
                  handleUploadUrl: "/api/upload",
                  contentType: file.type,
                  multipart: file.size > 20 * 1024 * 1024,
                  onUploadProgress: (p) => setProgress(Math.round(p.percentage)),
                })
              ).url
            : await uploadLocal(file, setProgress);
        media = { url, mime: file.type, size: file.size };
      }
      setProgress(100);

      const res = await fetch("/api/posts", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          caption,
          platforms: selected,
          mode,
          scheduledAt: mode === "schedule" ? new Date(when).toISOString() : undefined,
          media,
          options: tiktokOn && tt.privacy ? { tiktok: tt } : undefined,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.error ?? "Something went wrong");
      router.push(mode === "now" ? `/posts/${body.id}` : `/dashboard?tab=${mode === "draft" ? "drafts" : "upcoming"}`);
      router.refresh();
    } catch (err) {
      setError((err as Error).message);
      setProgress(null);
    }
  }

  const busy = progress !== null;
  const whenLabel = new Date(when).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

  return (
    <form onSubmit={submit} className="grid items-start gap-6 lg:grid-cols-[1fr_340px]">
      <div className="flex flex-col gap-6">
        <Section title="Media" hint="Image or video – optional for text-friendly platforms.">
          {file && preview ? (
            <div className="overflow-hidden rounded-xl border bg-slate-50">
              {mediaKind === "video" ? (
                <video src={preview} controls className="max-h-[420px] w-full bg-black object-contain" />
              ) : (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={preview} alt="" className="max-h-[420px] w-full object-contain" />
              )}
              <div className="flex items-center justify-between gap-2 border-t bg-white px-4 py-2.5 text-sm">
                <span className="flex min-w-0 items-center gap-2">
                  {mediaKind === "video" ? <Film className="size-4 text-pink-600" /> : <ImageIcon className="size-4 text-pink-600" />}
                  <span className="truncate font-medium">{file.name}</span>
                  <span className="text-muted-foreground shrink-0">{(file.size / 1024 / 1024).toFixed(1)} MB</span>
                </span>
                <Button type="button" size="sm" variant="ghost" onClick={clearFile}><X /> Remove</Button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => fileRef.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => { e.preventDefault(); setDragging(false); pickFile(e.dataTransfer.files[0]); }}
              className={cn(
                "flex w-full cursor-pointer flex-col items-center gap-3 rounded-xl border-2 border-dashed px-6 py-12 transition-colors",
                dragging ? "border-pink-400 bg-pink-50" : "border-slate-200 hover:border-pink-300 hover:bg-pink-50/40"
              )}
            >
              <span className="bg-brand flex size-12 items-center justify-center rounded-2xl text-white">
                <Upload className="size-5" />
              </span>
              <span className="text-sm font-medium">Drag & drop, or click to browse</span>
              <span className="text-muted-foreground text-xs">MP4, MOV, WebM, JPG, PNG, WebP · up to 500 MB</span>
            </button>
          )}
          <input ref={fileRef} type="file" accept="image/*,video/*" hidden onChange={(e) => pickFile(e.target.files?.[0])} />
        </Section>

        <Section title="Caption">
          <Textarea
            value={caption}
            onChange={(e) => setCaption(e.target.value)}
            placeholder="Write your caption, hashtags and links…"
            className="min-h-40 resize-y rounded-xl text-[15px] leading-relaxed"
          />
          <div className="mt-2 flex flex-wrap justify-between gap-2 text-xs">
            <span className="text-rose-600">
              {tooLong.length > 0 && `Too long for ${tooLong.map((p) => `${p.name} (${p.maxCaptionLength})`).join(", ")}`}
            </span>
            <span className={cn("text-muted-foreground tabular-nums", limit !== null && caption.length > limit && "font-semibold text-rose-600")}>
              {caption.length}{limit !== null && ` / ${limit}`}
            </span>
          </div>
        </Section>

        <Section
          title="Platforms"
          hint={
            <>
              <Zap className="inline size-3 text-emerald-600" /> Live = connected account
              {demo && <> · <FlaskConical className="inline size-3" /> Demo = simulated</>} ·{" "}
              <Link href="/accounts" className="font-medium text-pink-700 hover:underline">Manage accounts</Link>
            </>
          }
        >
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
            {platforms.map((p) => {
              const on = selected.includes(p.id);
              const reason = incompatible(p);
              const live = connected.includes(p.id);
              return (
                <button
                  type="button"
                  key={p.id}
                  onClick={() => toggle(p.id)}
                  className={cn(
                    "relative flex cursor-pointer items-center gap-3 rounded-xl border p-3 text-left transition-all",
                    on ? "border-slate-900 bg-slate-50 ring-1 ring-slate-900" : "hover:border-slate-300 hover:bg-slate-50",
                    reason && !on && "opacity-45"
                  )}
                >
                  <PlatformIcon id={p.id} className="size-9 rounded-lg" />
                  <span className="min-w-0">
                    <span className="block text-sm font-semibold">{p.name}</span>
                    <span className="text-muted-foreground flex items-center gap-1 text-xs">
                      {reason ? (
                        <span className="text-rose-600">{reason}</span>
                      ) : live ? (
                        <><Zap className="size-3 text-emerald-600" /> Live</>
                      ) : demo ? (
                        <><FlaskConical className="size-3" /> Demo</>
                      ) : (
                        "Not connected"
                      )}
                    </span>
                  </span>
                  {on && (
                    <span className="absolute top-2 right-2 bg-slate-900 flex size-5 items-center justify-center rounded-full text-white">
                      <Check className="size-3" />
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </Section>

        {tiktokOn && (
          <TikTokPanel
            value={tt}
            onChange={setTt}
            info={ttInfo}
            loading={ttLoading}
            loadError={ttError}
            mediaKind={mediaKind}
            videoSeconds={videoSeconds}
            demo={demo}
          />
        )}
      </div>

      <div className="flex flex-col gap-6 lg:sticky lg:top-8">
        <section className="shadow-soft rounded-2xl border bg-white p-5">
          <h2 className="mb-4 text-base font-semibold">When?</h2>
          <div className="grid grid-cols-3 gap-1 rounded-xl bg-slate-100 p-1">
            {([
              ["now", "Now", Send],
              ["schedule", "Schedule", CalendarClock],
              ["draft", "Draft", FileText],
            ] as const).map(([m, label, Icon]) => (
              <button
                type="button"
                key={m}
                onClick={() => setMode(m)}
                className={cn(
                  "flex cursor-pointer flex-col items-center gap-1 rounded-lg py-2 text-xs font-semibold transition-all",
                  mode === m ? "bg-white text-pink-700 shadow-sm" : "text-slate-500 hover:text-slate-800"
                )}
              >
                <Icon className="size-4" /> {label}
              </button>
            ))}
          </div>

          {mode === "schedule" && (
            <div className="mt-4 flex flex-col gap-2">
              <Label htmlFor="when">Date & time</Label>
              <Input id="when" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} required className="h-10 rounded-lg" />
              <div className="flex flex-wrap gap-1.5">
                {([["+1h", () => quick(1)], ["+3h", () => quick(3)], ["Tomorrow 09:00", () => quick(undefined, 9)], ["Tomorrow 18:00", () => quick(undefined, 18)]] as const).map(
                  ([label, fn]) => (
                    <button key={label} type="button" onClick={fn} className="cursor-pointer rounded-full border px-2.5 py-1 text-xs font-medium hover:border-pink-300 hover:bg-pink-50">
                      {label}
                    </button>
                  )
                )}
              </div>
              <p className="text-muted-foreground text-xs">Timezone: {Intl.DateTimeFormat().resolvedOptions().timeZone}</p>
            </div>
          )}

          {error && <p className="mt-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>}

          {busy && (
            <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-slate-100">
              <div className="bg-brand h-full transition-all" style={{ width: `${progress}%` }} />
            </div>
          )}

          <Button type="submit" size="lg" disabled={busy} className="bg-brand mt-4 h-11 w-full rounded-xl">
            {busy ? (
              <><Loader2 className="animate-spin" /> {progress! < 100 ? `Uploading… ${progress}%` : mode === "now" ? "Publishing…" : "Saving…"}</>
            ) : mode === "now" ? (
              <><Send /> Publish now</>
            ) : mode === "schedule" ? (
              <><CalendarClock /> Schedule post</>
            ) : (
              <><FileText /> Save draft</>
            )}
          </Button>
        </section>

        {/* Live preview */}
        <section className="shadow-soft rounded-2xl border bg-white p-5">
          <h2 className="mb-4 text-base font-semibold">Preview</h2>
          <div className="mx-auto w-full max-w-[260px] rounded-[28px] border-[6px] border-slate-900 bg-slate-900 shadow-xl">
            <div className="overflow-hidden rounded-[22px] bg-white">
              <div className="flex items-center gap-2 px-3 py-2.5">
                <span className="bg-brand size-6 rounded-full" />
                <span className="text-xs font-semibold">yourbrand</span>
              </div>
              <div className="flex aspect-[4/5] items-center justify-center bg-slate-100">
                {preview ? (
                  mediaKind === "video" ? (
                    <video src={preview} muted autoPlay loop playsInline className="size-full object-cover" />
                  ) : (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={preview} alt="" className="size-full object-cover" />
                  )
                ) : (
                  <ImageIcon className="size-8 text-slate-300" />
                )}
              </div>
              <p className="line-clamp-4 px-3 py-2.5 text-[11px] leading-relaxed whitespace-pre-wrap text-slate-700">
                <span className="font-semibold">yourbrand </span>
                {caption || <span className="text-slate-400">Your caption will appear here…</span>}
              </p>
            </div>
          </div>
          <div className="text-muted-foreground mt-4 flex items-center justify-between text-xs">
            <span>{selected.length} platform{selected.length === 1 ? "" : "s"}</span>
            <span>{mode === "now" ? "Right away" : mode === "schedule" ? whenLabel : "Saved as draft"}</span>
          </div>
        </section>
      </div>
    </form>
  );
}
