import { redirect } from "next/navigation";
import { CheckCircle2 } from "lucide-react";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { PageHeader } from "@/components/page-header";
import { DeleteAccountForm, PasswordForm, ProfileForm, ResendVerification } from "./forms";

export const metadata = { title: "Settings" };

function Section({ title, description, children }: { title: string; description?: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-6 border-t py-8 md:grid-cols-[240px_1fr]">
      <div>
        <h2 className="text-base font-semibold">{title}</h2>
        {description && <p className="text-muted-foreground mt-1 text-sm">{description}</p>}
      </div>
      <div>{children}</div>
    </section>
  );
}

export default async function SettingsPage() {
  const u = await requireUser();
  const user = await db.user.findUnique({ where: { id: u.id } });
  if (!user) redirect("/login");

  return (
    <div className="max-w-4xl">
      <PageHeader title="Settings" description="Your profile, password and account." />
      <Section title="Email" description="Used to sign in and for important messages about your account.">
        <p className="flex items-center gap-2 text-sm font-medium">
          {user.email}
          {user.emailVerifiedAt && (
            <span className="flex items-center gap-1 text-xs font-normal text-emerald-700">
              <CheckCircle2 className="size-3.5" /> Confirmed
            </span>
          )}
        </p>
        {!user.emailVerifiedAt && (
          <div className="mt-3 flex flex-col gap-2">
            <p className="text-muted-foreground text-sm">Not confirmed yet – check your inbox for the link.</p>
            <ResendVerification />
          </div>
        )}
      </Section>
      <Section title="Profile">
        <ProfileForm name={user.name ?? ""} />
      </Section>
      <Section title="Password">
        <PasswordForm />
      </Section>
      <Section title="Delete account" description="Removes all your data from Postkite.">
        <DeleteAccountForm email={user.email} />
      </Section>
    </div>
  );
}
