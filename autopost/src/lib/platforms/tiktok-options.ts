import { z } from "zod";

/** Client-safe: TikTok Direct Post options chosen in the composer. */
export const TIKTOK_PRIVACY = ["PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "SELF_ONLY"] as const;
export type TikTokPrivacy = (typeof TIKTOK_PRIVACY)[number];

export const tiktokPrivacyLabels: Record<TikTokPrivacy, string> = {
  PUBLIC_TO_EVERYONE: "Everyone",
  MUTUAL_FOLLOW_FRIENDS: "Friends",
  FOLLOWER_OF_CREATOR: "Followers",
  SELF_ONLY: "Only me",
};

export const tiktokOptionsSchema = z.object({
  privacy: z.enum(TIKTOK_PRIVACY),
  allowComment: z.boolean().default(false),
  allowDuet: z.boolean().default(false),
  allowStitch: z.boolean().default(false),
  /** Commercial content disclosure switched on. */
  commercial: z.boolean().default(false),
  /** "Your brand" – promoting yourself or your own business. */
  yourBrand: z.boolean().default(false),
  /** "Branded content" – promoting a third party. */
  brandedContent: z.boolean().default(false),
});
export type TikTokOptions = z.infer<typeof tiktokOptionsSchema>;

export interface TikTokCreatorInfo {
  connected: boolean;
  nickname?: string;
  username?: string;
  avatarUrl?: string;
  privacyOptions?: TikTokPrivacy[];
  commentDisabled?: boolean;
  duetDisabled?: boolean;
  stitchDisabled?: boolean;
  maxVideoSeconds?: number;
}
