"use client";

import { useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Upload, X, Send, CalendarClock, FileText, FlaskConical, Zap } from "lucide-react";
import { upload } from "@vercel/blob/client";
import type { PlatformInfo } from "@/lib/platforms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

type Mode = "now" | "schedule" | "draft";

function toLocalInput(d: Date) {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

type Props = { platforms: PlatformInfo[]; connected: string[]; storage: "blob" | "local"; demo: boolean };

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
      if (xhr.status >= 400) reject(new Error(body.error ?? "Opplasting feilet"));
      else resolve(body.url);
    };
    xhr.onerror = () => reject(new Error("Nettverksfeil under opplasting"));
    xhr.send(fd);
  });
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

  const mediaKind = file ? (file.type.startsWith("video/") ? "video" : "image") : null;

  function pickFile(f: File | null | undefined) {
    if (!f) return;
    if (!f.type.startsWith("image/") && !f.type.startsWith("video/")) return setError("Kun bilde eller video");
    if (preview) URL.revokeObjectURL(preview);
    setFile(f);
    setPreview(URL.createObjectURL(f));
    setError(null);
  }

  function clearFile() {
    if (preview) URL.revokeObjectURL(preview);
    setFile(null);
    setPreview(null);
    if (fileRef.current) fileRef.current.value = "";
  }

  /** Why a platform can't take this post (null = compatible). */
  const incompatible = (p: PlatformInfo): string | null => {
    if (mediaKind && !p.supports[mediaKind]) return `Støtter ikke ${mediaKind === "video" ? "video" : "bilder"}`;
    if (!mediaKind && p.requiresMedia) return "Krever bilde/video";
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
    if (selected.length === 0) return setError("Velg minst én plattform");
    if (blocked.length) return setError(`${blocked.map((p) => p.name).join(", ")}: ${incompatible(blocked[0])}`);
    if (tooLong.length) return setError(`Teksten er for lang for ${tooLong.map((p) => p.name).join(", ")}`);

    setProgress(0);
    try {
      // 1) Upload media (straight to Vercel Blob in production)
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

      // 2) Create (and maybe publish) the post
      const res = await fetch("/api/posts", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          caption,
          platforms: selected,
          mode,
          scheduledAt: mode === "schedule" ? new Date(when).toISOString() : undefined,
          media,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.error ?? "Noe gikk galt");
      router.push(mode === "now" ? `/posts/${body.id}` : `/dashboard?tab=${mode === "draft" ? "drafts" : "upcoming"}`);
      router.refresh();
    } catch (err) {
      setError((err as Error).message);
      setProgress(null);
    }
  }

  const busy = progress !== null;

  return (
    <form onSubmit={submit} className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <div className="flex flex-col gap-6">
        {/* Media */}
        <Card>
          <CardHeader>
            <CardTitle>Media</CardTitle>
            <CardDescription>Bilde eller video (valgfritt for tekstplattformer)</CardDescription>
          </CardHeader>
          <CardContent>
            {file && preview ? (
              <div className="relative overflow-hidden rounded-lg border bg-black/5">
                {mediaKind === "video" ? (
                  <video src={preview} controls className="max-h-96 w-full object-contain" />
                ) : (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={preview} alt="" className="max-h-96 w-full object-contain" />
                )}
                <div className="flex items-center justify-between gap-2 border-t bg-white/80 px-3 py-2 text-xs dark:bg-black/60">
                  <span className="truncate">{file.name} · {(file.size / 1024 / 1024).toFixed(1)} MB</span>
                  <Button type="button" size="sm" variant="ghost" onClick={clearFile}><X /> Fjern</Button>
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
                  "text-muted-foreground flex w-full cursor-pointer flex-col items-center gap-2 rounded-lg border-2 border-dashed p-10 transition-colors",
                  dragging ? "border-foreground bg-accent" : "hover:bg-accent/50"
                )}
              >
                <Upload className="size-8" />
                <span className="text-sm">Dra og slipp, eller klikk for å velge fil</span>
              </button>
            )}
            <input ref={fileRef} type="file" accept="image/*,video/*" hidden onChange={(e) => pickFile(e.target.files?.[0])} />
          </CardContent>
        </Card>

        {/* Caption */}
        <Card>
          <CardHeader>
            <CardTitle>Tekst</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2">
            <Textarea
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
              placeholder="Skriv caption, hashtags, lenker…"
              className="min-h-36"
            />
            <div className="text-muted-foreground flex flex-wrap justify-between gap-2 text-xs">
              <span>
                {tooLong.length > 0 && (
                  <span className="text-destructive">For lang for: {tooLong.map((p) => `${p.name} (${p.maxCaptionLength})`).join(", ")}</span>
                )}
              </span>
              <span className={cn(limit !== null && caption.length > limit && "text-destructive font-medium")}>
                {caption.length}{limit !== null && ` / ${limit}`}
              </span>
            </div>
          </CardContent>
        </Card>

        {/* Platforms */}
        <Card>
          <CardHeader>
            <CardTitle>Plattformer</CardTitle>
            <CardDescription>
              <Zap className="inline size-3" /> Live = ekte posting via koblet konto
              {demo && <> · <FlaskConical className="inline size-3" /> Demo = simulert (ingen konto koblet)</>}.{" "}
              <Link href="/accounts" className="underline">Koble kontoer</Link>
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-2 sm:grid-cols-3">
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
                    "flex cursor-pointer flex-col items-start gap-1 rounded-lg border p-3 text-left transition-all",
                    on ? "border-foreground ring-foreground/20 ring-2" : "hover:bg-accent/50",
                    reason && !on && "opacity-50"
                  )}
                >
                  <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium", p.color)}>{p.name}</span>
                  <span className="text-muted-foreground flex items-center gap-1 text-xs">
                    {live ? <><Zap className="size-3 text-emerald-600" /> Live</> : demo ? <><FlaskConical className="size-3" /> Demo</> : "Ikke koblet"}
                  </span>
                  {reason && <span className="text-destructive text-xs">{reason}</span>}
                </button>
              );
            })}
          </CardContent>
        </Card>
      </div>

      {/* When */}
      <div className="flex flex-col gap-6">
        <Card className="lg:sticky lg:top-8">
          <CardHeader>
            <CardTitle>Når?</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="grid grid-cols-3 gap-1 rounded-lg border p-1">
              {([
                ["now", "Nå", Send],
                ["schedule", "Planlegg", CalendarClock],
                ["draft", "Utkast", FileText],
              ] as const).map(([m, label, Icon]) => (
                <button
                  type="button"
                  key={m}
                  onClick={() => setMode(m)}
                  className={cn(
                    "flex cursor-pointer flex-col items-center gap-1 rounded-md py-2 text-xs font-medium",
                    mode === m ? "bg-primary text-primary-foreground" : "hover:bg-accent"
                  )}
                >
                  <Icon className="size-4" /> {label}
                </button>
              ))}
            </div>

            {mode === "schedule" && (
              <div className="flex flex-col gap-2">
                <Label htmlFor="when">Dato og tid</Label>
                <Input id="when" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} required />
                <div className="flex flex-wrap gap-1">
                  <Button type="button" size="sm" variant="outline" onClick={() => quick(1)}>+1 t</Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => quick(3)}>+3 t</Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => quick(undefined, 9)}>I morgen 09</Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => quick(undefined, 18)}>I morgen 18</Button>
                </div>
                <p className="text-muted-foreground text-xs">
                  Tidssone: {Intl.DateTimeFormat().resolvedOptions().timeZone}
                </p>
              </div>
            )}

            <div className="text-muted-foreground text-xs">
              {selected.length} plattform{selected.length === 1 ? "" : "er"} valgt
            </div>

            {error && <p className="text-destructive text-sm">{error}</p>}

            {busy && (
              <div className="bg-muted h-2 overflow-hidden rounded-full">
                <div className="bg-primary h-full transition-all" style={{ width: `${progress}%` }} />
              </div>
            )}

            <Button type="submit" size="lg" disabled={busy}>
              {busy
                ? progress! < 100 ? `Laster opp… ${progress}%` : mode === "now" ? "Publiserer…" : "Lagrer…"
                : mode === "now" ? <><Send /> Publiser nå</> : mode === "schedule" ? <><CalendarClock /> Planlegg post</> : <><FileText /> Lagre utkast</>}
            </Button>
          </CardContent>
        </Card>
      </div>
    </form>
  );
}
