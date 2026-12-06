import { randomUUID } from "node:crypto";
import type { PlatformDefinition, PublishInput, PublishResult } from "./types";
import { PublishError } from "./types";

/**
 * Demo-mode publisher, used when a platform has no connected account (DEMO_MODE=on).
 * Validates like the real API would, waits a bit, returns a fake id.
 * SIMULATE_FAILURE_RATE=0.2 lets you test error handling.
 */
export async function simulatePublish(
  def: Pick<PlatformDefinition, "id" | "name" | "supports" | "requiresMedia" | "maxCaptionLength">,
  input: PublishInput
): Promise<PublishResult> {
  if (def.requiresMedia && !input.media) throw new PublishError(`${def.name} requires an image or video`);
  if (input.media && !def.supports[input.media.type])
    throw new PublishError(`${def.name} does not support ${input.media.type === "video" ? "videos" : "images"}`);
  if (input.caption.length > def.maxCaptionLength)
    throw new PublishError(`Caption is too long for ${def.name} (max ${def.maxCaptionLength})`);

  await new Promise((r) => setTimeout(r, 300 + Math.random() * 600));
  if (Math.random() < Number(process.env.SIMULATE_FAILURE_RATE ?? 0)) throw new PublishError(`Simulated error from ${def.name}`, true);
  return { externalId: `demo_${randomUUID().slice(0, 12)}` };
}
