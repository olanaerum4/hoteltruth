import { randomUUID } from "node:crypto";
import type { PlatformDefinition, PublishInput, PublishResult } from "./types";
import { PublishError } from "./types";

/**
 * Mock publisher: validates input like the real API would, waits a bit,
 * and returns a fake post id/url. Set SIMULATE_FAILURE_RATE=0.2 to test error handling.
 */
export async function simulatePublish(
  def: Pick<PlatformDefinition, "name" | "supports" | "requiresMedia" | "maxCaptionLength">,
  input: PublishInput,
  urlFor: (id: string) => string
): Promise<PublishResult> {
  if (def.requiresMedia && !input.media) throw new PublishError(`${def.name} krever bilde eller video`);
  if (input.media && !def.supports[input.media.type])
    throw new PublishError(`${def.name} støtter ikke ${input.media.type === "video" ? "video" : "bilder"}`);
  if (input.caption.length > def.maxCaptionLength)
    throw new PublishError(`Teksten er for lang for ${def.name} (maks ${def.maxCaptionLength})`);

  await new Promise((r) => setTimeout(r, 400 + Math.random() * 800));
  const failRate = Number(process.env.SIMULATE_FAILURE_RATE ?? 0);
  if (Math.random() < failRate) throw new PublishError(`Simulert feil fra ${def.name}`, true);

  const id = randomUUID().slice(0, 12);
  return { externalId: `sim_${id}`, externalUrl: urlFor(id) };
}
