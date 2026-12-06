import { createToken } from "@/lib/tokens";
import { actionEmail, sendEmail } from "@/lib/email";
import { appUrl } from "@/lib/media-url";

export async function sendVerificationEmail(user: { id: string; email: string; name?: string | null }) {
  const token = await createToken(user.id, "verify", 3 * 24 * 3600 * 1000);
  const url = `${appUrl()}/verify-email?token=${token}`;
  const { html, text } = actionEmail({
    heading: `Confirm your email${user.name ? `, ${user.name.split(" ")[0]}` : ""}`,
    body: "Thanks for signing up for Postkite. Confirm your email address so we can reach you about your posts and your account.",
    button: "Confirm email",
    url,
    footer: "This link expires in 3 days. If you didn't create a Postkite account, you can ignore this email.",
  });
  return sendEmail({ to: user.email, subject: "Confirm your email for Postkite", html, text });
}

export async function sendPasswordResetEmail(user: { id: string; email: string }) {
  const token = await createToken(user.id, "reset", 3600 * 1000);
  const url = `${appUrl()}/reset-password?token=${token}`;
  const { html, text } = actionEmail({
    heading: "Reset your password",
    body: "Someone (hopefully you) asked to reset the password for your Postkite account. Choose a new one with the button below.",
    button: "Choose a new password",
    url,
    footer: "This link expires in 1 hour and can only be used once. If you didn't ask for this, you can ignore this email – your password stays the same.",
  });
  return sendEmail({ to: user.email, subject: "Reset your Postkite password", html, text });
}
