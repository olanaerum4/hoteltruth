import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { platforms, platformInfo } from "@/lib/platforms";
import { storageMode } from "@/lib/storage";
import { NewPostForm } from "./new-post-form";

export default async function NewPostPage() {
  const user = await requireUser();
  const accounts = await db.platformAccount.findMany({ where: { userId: user.id }, select: { platform: true } });
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">Ny post</h1>
        <p className="text-muted-foreground text-sm">Last opp én gang – publiser overalt.</p>
      </div>
      <NewPostForm platforms={platforms.map(platformInfo)} connected={accounts.map((a) => a.platform)}
        storage={storageMode()}
        demo={process.env.DEMO_MODE !== "off"}
      />
    </div>
  );
}
