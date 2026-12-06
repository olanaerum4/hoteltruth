import Link from "next/link";
import type { Metadata } from "next";
import { legal } from "@/lib/legal";

export const metadata: Metadata = { title: "Privacy Policy" };

export default function PrivacyPage() {
  const mail = <a href={`mailto:${legal.email}`}>{legal.email}</a>;
  return (
    <>
      <h1>Privacy Policy</h1>
      <p className="text-muted-foreground">Last updated: {legal.updated}</p>
      <p>
        Postkite lets you schedule and publish your own content to your own social media accounts. This policy explains
        what personal data we process, why, and the rights you have under the EU/EEA General Data Protection Regulation
        (GDPR).
      </p>

      <h2>Who is responsible</h2>
      <p>
        The data controller is {legal.name}
        {legal.details ? ` (${legal.details})` : ""}. Contact us about anything in this policy at {mail}.
      </p>

      <h2>What we collect</h2>
      <ul>
        <li><strong>Account data</strong> – your email address, name (optional) and a hashed password. We never see or store your password in plain text.</li>
        <li><strong>Content</strong> – captions, images and videos you upload, the platforms you choose and when posts should go out.</li>
        <li>
          <strong>Connected platforms</strong> – when you connect TikTok, Instagram, YouTube, Facebook, X, LinkedIn or
          another network, we store the access tokens it issues and basic profile data (username, account ID). Tokens and
          credentials are encrypted at rest with AES-256-GCM.
        </li>
        <li><strong>Publishing results</strong> – post IDs, links and error messages returned by the platforms.</li>
        <li><strong>Technical data</strong> – IP address and timestamps in server logs and for rate limiting (to stop abuse such as password guessing), and error reports if something breaks.</li>
      </ul>
      <p>We only set the cookies needed to keep you signed in and to complete platform sign-in securely. We don&apos;t use advertising or tracking cookies.</p>

      <h2>Why we use it (legal basis)</h2>
      <ul>
        <li>To provide the service you signed up for – publishing your content to the accounts you connect at the times you choose (contract, GDPR art. 6(1)(b)).</li>
        <li>To keep the service secure and working – rate limiting, logs and error reports (legitimate interest, art. 6(1)(f)).</li>
        <li>To send account emails – confirming your address and resetting your password (contract).</li>
      </ul>
      <p>We don&apos;t sell your data, use it for advertising, or use your content to train AI models.</p>

      <h2>Platform data (TikTok, Instagram, YouTube and others)</h2>
      <p>
        We request only the permissions needed to identify your account and publish on your behalf – for example
        TikTok <code>user.info.basic</code>, <code>video.upload</code> and <code>video.publish</code>; Instagram{" "}
        <code>instagram_business_basic</code> and <code>instagram_business_content_publish</code>; YouTube{" "}
        <code>youtube.upload</code>. We don&apos;t read your followers, messages or other content. Data received from
        Google APIs is used in line with the Google API Services User Data Policy, including the Limited Use requirements.
        You can revoke access at any time in Postkite (Accounts → Disconnect) or in the platform&apos;s own settings.
      </p>

      <h2>Who processes data for us</h2>
      <ul>
        <li><strong>Vercel Inc.</strong> (USA) – hosting of the app and uploaded media files.</li>
        <li><strong>Supabase Inc.</strong> – database, hosted in the EU (Stockholm, Sweden).</li>
        <li><strong>Resend</strong> (USA) – sending account emails.</li>
        <li><strong>Sentry</strong> (USA) – error reports, if enabled.</li>
        <li>The social platforms you choose to publish to receive the content you send them, under their own privacy policies.</li>
      </ul>
      <p>
        Transfers to the USA are covered by the EU–US Data Privacy Framework and/or the European Commission&apos;s Standard
        Contractual Clauses.
      </p>

      <h2>How long we keep it</h2>
      <ul>
        <li>Your account and content: until you delete them or your account.</li>
        <li>Deleting a post deletes its uploaded media. Disconnecting a platform deletes its tokens immediately.</li>
        <li>Deleting your account removes all of the above straight away. Backups are overwritten within 30 days.</li>
        <li>Rate-limit records: about 24 hours. Server logs and error reports: up to 30 days.</li>
      </ul>

      <h2>Your rights</h2>
      <p>
        You can access, correct, export or delete your data, object to or restrict processing, and withdraw consent at any
        time. Most of this you can do yourself under <Link href="/settings">Settings</Link>; see also{" "}
        <Link href="/data-deletion">how to delete your data</Link>. For anything else, email {mail} – we reply within 30
        days. You also have the right to complain to the data protection authority, in Norway{" "}
        <a href="https://www.datatilsynet.no" rel="noreferrer">Datatilsynet</a>.
      </p>

      <h2>Changes</h2>
      <p>If we make material changes we&apos;ll tell you by email or in the app before they take effect.</p>
    </>
  );
}
