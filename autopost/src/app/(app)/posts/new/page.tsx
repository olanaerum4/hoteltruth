import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { platforms, platformInfo } from "@/lib/platforms";
import { storageMode } from "@/lib/storage";
import { PageHeader } from "@/components/page-header";
import { NewPostForm } from "./new-post-form";

export const metadata = { title: "New post" };

export default async function NewPostPage() {
  const user = await requireUser();
  const accounts = await db.platformAccount.findMany({ where: { userId: user.id }, select: { platform: true } });
  return (
    <div>
      <PageHeader title="Create a post" description="Upload once, publish everywhere." />
      <NewPostForm
        platforms={platforms.map(platformInfo)}
        connected={accounts.map((a) => a.platform)}
        storage={storageMode()}
        demo={process.env.DEMO_MODE !== "off"}
      />
    </div>
  );
}
