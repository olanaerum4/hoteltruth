import type { Metadata } from "next";
import Link from "next/link";
import { legal } from "@/lib/legal";

export const metadata: Metadata = { title: "Delete your data" };

export default function DataDeletionPage() {
  return (
    <>
      <h1>Delete your data</h1>
      <p className="text-muted-foreground">Last updated: {legal.updated}</p>
      <p>You can remove your data from Postkite at any time, in whichever of these ways suits you.</p>

      <h2>Delete everything</h2>
      <ol className="list-decimal space-y-1.5 pl-5">
        <li>Sign in and open <Link href="/settings">Settings</Link>.</li>
        <li>Under “Delete account”, choose <strong>Delete my account</strong> and confirm with your email address.</li>
      </ol>
      <p>
        This immediately deletes your account, all posts and uploaded files, and the access tokens for every connected
        platform. Posts that were already published stay on the platforms – remove them there if you want them gone.
      </p>

      <h2>Disconnect a single platform</h2>
      <p>
        On <Link href="/accounts">Accounts</Link>, choose <strong>Disconnect</strong> next to the platform. Its stored tokens
        are deleted at once. You can also revoke Postkite&apos;s access in the platform itself – for Facebook and Instagram:
        Settings → Apps and websites (Facebook) or Settings → Security → Apps and websites (Instagram).
      </p>

      <h2>Can&apos;t sign in?</h2>
      <p>
        Email <a href={`mailto:${legal.email}`}>{legal.email}</a> from the address you signed up with and ask us to delete
        your data. We&apos;ll confirm within 30 days.
      </p>
    </>
  );
}
