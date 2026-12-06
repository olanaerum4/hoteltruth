import type { Metadata } from "next";

export const metadata: Metadata = { title: "Privacy Policy – AutoPost" };

export default function PrivacyPage() {
  return (
    <>
      <h1>Privacy Policy</h1>
      <p className="text-muted-foreground">Last updated: December 2026</p>
      <p>
        AutoPost is a personal publishing tool that lets its operator schedule and publish their own content to their own
        social media accounts (TikTok, Instagram, YouTube, Facebook, X, LinkedIn and others).
      </p>
      <h2>Data we collect</h2>
      <ul>
        <li>Account data: email address, name and a hashed password for logging in to AutoPost.</li>
        <li>Content you create: captions, images and videos you upload, and when you want them published.</li>
        <li>
          Connected accounts: when you connect a platform, we store the access tokens that platform issues and basic profile
          information (such as username and account ID). Tokens are encrypted at rest (AES-256-GCM).
        </li>
        <li>Publishing results: post IDs, links and error messages returned by the platforms.</li>
      </ul>
      <h2>How we use it</h2>
      <p>
        Data is used only to publish the content you choose, to the accounts you connect, at the time you choose. We do not
        sell data, use it for advertising, or share it with anyone other than the platform you publish to.
      </p>
      <h2>TikTok and Instagram data</h2>
      <p>
        We request only the permissions needed to read your basic profile and publish content on your behalf
        (TikTok: user.info.basic, video.publish, video.upload; Instagram: instagram_business_basic,
        instagram_business_content_publish). We do not read your followers, messages or other content.
      </p>
      <h2>Storage and retention</h2>
      <p>
        Data is stored with our infrastructure providers (Vercel and Supabase, EU region). Deleting a post deletes its media
        from AutoPost. Disconnecting an account deletes its stored tokens immediately. You can request deletion of all your
        data at any time.
      </p>
      <h2>Contact</h2>
      <p>Questions or deletion requests: contact the operator of this AutoPost instance via the email used to register.</p>
    </>
  );
}
