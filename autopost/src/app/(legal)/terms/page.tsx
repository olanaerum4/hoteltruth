import type { Metadata } from "next";
import Link from "next/link";
import { legal } from "@/lib/legal";

export const metadata: Metadata = { title: "Terms of Service" };

export default function TermsPage() {
  return (
    <>
      <h1>Terms of Service</h1>
      <p className="text-muted-foreground">Last updated: {legal.updated}</p>
      <p>
        These terms apply between you and {legal.name}
        {legal.details ? ` (${legal.details})` : ""} (“we”) when you use Postkite. By creating an account you agree to them.
      </p>

      <h2>The service</h2>
      <p>
        Postkite lets you upload content once and publish or schedule it to social media accounts you connect. We publish
        what you ask us to, when you ask us to, using each platform&apos;s official API.
      </p>

      <h2>Your account</h2>
      <ul>
        <li>You must be at least 16 years old (or the minimum age required by the platforms you use).</li>
        <li>Keep your password safe. You&apos;re responsible for activity on your account.</li>
        <li>You may only connect accounts you own or are authorised to manage.</li>
      </ul>

      <h2>Your content</h2>
      <p>
        You keep all rights to your content. You give us permission to store, process and transmit it only as needed to
        publish it where you choose. You&apos;re responsible for having the rights to what you post and for following each
        platform&apos;s rules and community guidelines.
      </p>
      <p>Don&apos;t use Postkite for spam, illegal content, harassment, impersonation, or to get around a platform&apos;s limits or bans. We may suspend accounts that do.</p>

      <h2>Third-party platforms</h2>
      <p>
        TikTok, Instagram, YouTube and the other networks are independent services. They may delay, reject, limit or remove
        posts, or change their APIs. We&apos;re not responsible for their decisions, but we&apos;ll show you any error they
        return and retry temporary failures automatically.
      </p>

      <h2>Availability and liability</h2>
      <p>
        We work to keep Postkite reliable, but it&apos;s provided “as is” and we can&apos;t guarantee that every post goes out at
        exactly the scheduled minute. To the extent the law allows, we&apos;re not liable for indirect losses such as lost
        revenue or reach. Nothing in these terms limits rights you have as a consumer under mandatory law.
      </p>

      <h2>Ending</h2>
      <p>
        You can delete your account at any time under <Link href="/settings">Settings</Link>, which removes your data as
        described in our <Link href="/privacy">Privacy Policy</Link>. We may end the service with reasonable notice.
      </p>

      <h2>Changes and law</h2>
      <p>
        We&apos;ll give notice of material changes before they apply. These terms are governed by the laws of {legal.country}.
        Questions: <a href={`mailto:${legal.email}`}>{legal.email}</a>.
      </p>
    </>
  );
}
