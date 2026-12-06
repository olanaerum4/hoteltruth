/**
 * Error reporting. Uses Sentry when SENTRY_DSN is set; otherwise just logs.
 * Kept server-only and lazily loaded so it adds nothing to the browser bundle.
 */
export const monitoringEnabled = () => !!process.env.SENTRY_DSN;

export async function reportError(err: unknown, context?: Record<string, unknown>) {
  console.error("[error]", err, context ?? "");
  if (!monitoringEnabled()) return;
  try {
    const Sentry = await import("@sentry/nextjs");
    Sentry.captureException(err, { extra: context });
  } catch {
    /* never let reporting break the caller */
  }
}
