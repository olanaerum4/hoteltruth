"use client";

import Link from "next/link";
import { Loader2 } from "lucide-react";
import { PlatformIcon } from "@/components/platform-badge";
import { cn } from "@/lib/utils";
import {
  TIKTOK_PRIVACY,
  tiktokPrivacyLabels,
  type TikTokCreatorInfo,
  type TikTokPrivacy,
} from "@/lib/platforms/tiktok-options";

/** Composer state: privacy has no default – the creator must choose. */
export type TikTokDraft = {
  privacy: TikTokPrivacy | "";
  allowComment: boolean;
  allowDuet: boolean;
  allowStitch: boolean;
  commercial: boolean;
  yourBrand: boolean;
  brandedContent: boolean;
};

export const emptyTikTokDraft: TikTokDraft = {
  privacy: "",
  allowComment: false,
  allowDuet: false,
  allowStitch: false,
  commercial: false,
  yourBrand: false,
  brandedContent: false,
};

const MUSIC_URL = "https://www.tiktok.com/legal/page/global/music-usage-confirmation/en";
const BRANDED_URL = "https://www.tiktok.com/legal/page/global/bc-policy/en";

/** Returns a user-facing problem with the TikTok choices, or null when the post may be sent. */
export function validateTikTok(d: TikTokDraft, info: TikTokCreatorInfo | null, videoSeconds: number | null): string | null {
  if (!d.privacy) return "TikTok: choose who can view this post";
  if (d.commercial && !d.yourBrand && !d.brandedContent) return "TikTok: select what your commercial content promotes";
  if (d.commercial && d.brandedContent && d.privacy === "SELF_ONLY") return "TikTok: branded content can't be private";
  if (info?.maxVideoSeconds && videoSeconds && videoSeconds > info.maxVideoSeconds)
    return `TikTok: this video is ${Math.round(videoSeconds)}s – your account allows up to ${info.maxVideoSeconds}s`;
  return null;
}

function Toggle({ checked, disabled, onChange, label, hint }: { checked: boolean; disabled?: boolean; onChange: (v: boolean) => void; label: string; hint?: string }) {
  return (
    <label className={cn("flex cursor-pointer items-center justify-between gap-3 py-1.5", disabled && "cursor-not-allowed opacity-50")}>
      <span className="text-sm">
        {label}
        {hint && <span className="text-muted-foreground block text-xs">{hint}</span>}
      </span>
      <input
        type="checkbox"
        role="switch"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        className="size-4 accent-slate-900"
      />
    </label>
  );
}

export function TikTokPanel({
  value,
  onChange,
  info,
  loading,
  loadError,
  mediaKind,
  videoSeconds,
  demo,
}: {
  value: TikTokDraft;
  onChange: (v: TikTokDraft) => void;
  info: TikTokCreatorInfo | null;
  loading: boolean;
  loadError: string | null;
  mediaKind: "image" | "video" | null;
  videoSeconds: number | null;
  demo: boolean;
}) {
  const set = (patch: Partial<TikTokDraft>) => onChange({ ...value, ...patch });
  const live = !!info?.connected;
  const options: TikTokPrivacy[] = live && info?.privacyOptions?.length ? info.privacyOptions : [...TIKTOK_PRIVACY];
  const brandedBlocksPrivate = value.commercial && value.brandedContent;
  const tooLong = !!(live && info?.maxVideoSeconds && videoSeconds && videoSeconds > info.maxVideoSeconds);
  const isVideo = mediaKind !== "image";

  return (
    <section className="shadow-soft rounded-2xl border bg-white p-6" aria-label="TikTok post settings">
      <div className="mb-4 flex items-center gap-3">
        <PlatformIcon id="tiktok" className="size-9 rounded-lg" />
        <div className="min-w-0">
          <h2 className="text-base font-semibold">TikTok settings</h2>
          <p className="text-muted-foreground text-sm">
            {loading ? (
              <span className="inline-flex items-center gap-1.5"><Loader2 className="size-3.5 animate-spin" /> Loading your TikTok account…</span>
            ) : live ? (
              <span className="inline-flex items-center gap-2">
                {info?.avatarUrl && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={info.avatarUrl} alt="" className="size-5 rounded-full" />
                )}
                Posting to <strong className="text-foreground">{info?.nickname ?? info?.username}</strong>
              </span>
            ) : loadError ? (
              <span className="text-rose-600">{loadError}</span>
            ) : (
              <>
                {demo ? "Demo – no TikTok account connected. " : "No TikTok account connected. "}
                <Link href="/accounts" className="font-medium text-pink-700 hover:underline">Connect TikTok</Link>
              </>
            )}
          </p>
        </div>
      </div>

      {tooLong && (
        <p className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">
          This video is {Math.round(videoSeconds!)}s long, but your TikTok account allows up to {info!.maxVideoSeconds}s.
        </p>
      )}

      <div className="flex flex-col gap-5">
        <div>
          <label htmlFor="tt-privacy" className="mb-1.5 block text-sm font-medium">Who can view this post</label>
          <select
            id="tt-privacy"
            value={value.privacy}
            onChange={(e) => set({ privacy: e.target.value as TikTokPrivacy | "" })}
            className="border-input h-10 w-full rounded-lg border bg-white px-3 text-sm"
          >
            <option value="" disabled>Select who can view…</option>
            {options.map((o) => (
              <option key={o} value={o} disabled={o === "SELF_ONLY" && brandedBlocksPrivate}>
                {tiktokPrivacyLabels[o]}
                {o === "SELF_ONLY" && brandedBlocksPrivate ? " (not available for branded content)" : ""}
              </option>
            ))}
          </select>
        </div>

        <div>
          <p className="mb-1 text-sm font-medium">Allow users to</p>
          <div className="divide-y">
            <Toggle label="Comment" checked={value.allowComment} disabled={live && info?.commentDisabled} onChange={(v) => set({ allowComment: v })} hint={live && info?.commentDisabled ? "Turned off in your TikTok settings" : undefined} />
            {isVideo && (
              <>
                <Toggle label="Duet" checked={value.allowDuet} disabled={live && info?.duetDisabled} onChange={(v) => set({ allowDuet: v })} hint={live && info?.duetDisabled ? "Turned off in your TikTok settings" : undefined} />
                <Toggle label="Stitch" checked={value.allowStitch} disabled={live && info?.stitchDisabled} onChange={(v) => set({ allowStitch: v })} hint={live && info?.stitchDisabled ? "Turned off in your TikTok settings" : undefined} />
              </>
            )}
          </div>
        </div>

        <div className="rounded-xl border bg-slate-50 p-4">
          <Toggle
            label="Disclose post content"
            hint="Turn on to disclose that this video promotes goods or services in exchange for something of value."
            checked={value.commercial}
            onChange={(v) =>
              set({
                commercial: v,
                ...(v ? {} : { yourBrand: false, brandedContent: false }),
              })
            }
          />
          {value.commercial && (
            <div className="mt-2 flex flex-col gap-1 border-t pt-3">
              <Toggle label="Your brand" hint="You are promoting yourself or your own business." checked={value.yourBrand} onChange={(v) => set({ yourBrand: v })} />
              <Toggle
                label="Branded content"
                hint="You are promoting another brand or a third party."
                checked={value.brandedContent}
                onChange={(v) => set({ brandedContent: v, ...(v && value.privacy === "SELF_ONLY" ? { privacy: "" as const } : {}) })}
              />
              {!value.yourBrand && !value.brandedContent && (
                <p className="mt-1 text-xs text-amber-700">Select at least one option to continue.</p>
              )}
              {(value.yourBrand || value.brandedContent) && (
                <p className="text-muted-foreground mt-1 text-xs">
                  {value.brandedContent
                    ? "Your video will be labeled “Paid partnership”."
                    : "Your video will be labeled “Promotional content”."}
                </p>
              )}
            </div>
          )}
        </div>

        <p className="text-muted-foreground text-xs leading-relaxed">
          By posting, you agree to TikTok&apos;s{" "}
          {value.commercial && value.brandedContent && (
            <>
              <a href={BRANDED_URL} target="_blank" rel="noreferrer" className="font-medium text-pink-700 hover:underline">Branded Content Policy</a> and{" "}
            </>
          )}
          <a href={MUSIC_URL} target="_blank" rel="noreferrer" className="font-medium text-pink-700 hover:underline">Music Usage Confirmation</a>.
          {" "}Content posted to TikTok may take a few minutes to process before it appears on your profile.
        </p>
      </div>
    </section>
  );
}
