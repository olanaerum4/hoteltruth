import type { Metadata } from "next";

export const metadata: Metadata = { title: "Terms of Service – AutoPost" };

export default function TermsPage() {
  return (
    <>
      <h1>Terms of Service</h1>
      <p className="text-muted-foreground">Last updated: December 2026</p>
      <p>
        AutoPost is a private tool for scheduling and publishing content to social media accounts owned by its user. By using
        AutoPost you agree to these terms.
      </p>
      <h2>Your content and accounts</h2>
      <ul>
        <li>You only connect accounts you own or are authorized to manage.</li>
        <li>You are responsible for the content you publish and for following each platform&apos;s terms and community guidelines.</li>
        <li>You can disconnect any platform at any time, which revokes AutoPost&apos;s stored access.</li>
      </ul>
      <h2>Service</h2>
      <p>
        AutoPost publishes content at the times you schedule, but platforms may delay, reject or remove posts. The service is
        provided &quot;as is&quot; without warranties.
      </p>
      <h2>Privacy</h2>
      <p>
        See the <a href="/privacy" className="underline">Privacy Policy</a> for how data is handled.
      </p>
    </>
  );
}
