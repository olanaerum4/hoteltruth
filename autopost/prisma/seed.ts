import { PrismaClient } from "@prisma/client";
import bcrypt from "bcryptjs";

const db = new PrismaClient();

async function main() {
  const email = "demo@autopost.dev";
  const user = await db.user.upsert({
    where: { email },
    update: {},
    create: { email, name: "Demo", passwordHash: await bcrypt.hash("demo1234", 10) },
  });

  if ((await db.post.count({ where: { userId: user.id } })) === 0) {
    const inMinutes = (m: number) => new Date(Date.now() + m * 60_000);
    await db.post.create({
      data: {
        userId: user.id,
        caption: "Første planlagte post 🚀 publiseres automatisk om 2 minutter!",
        status: "SCHEDULED",
        scheduledAt: inMinutes(2),
        targets: { create: [{ platform: "x" }, { platform: "linkedin" }, { platform: "discord" }] },
      },
    });
    await db.post.create({
      data: {
        userId: user.id,
        caption: "Ukesoppsummering – kommer i morgen tidlig ☀️",
        status: "SCHEDULED",
        scheduledAt: inMinutes(60 * 18),
        targets: { create: [{ platform: "facebook" }, { platform: "mastodon" }] },
      },
    });
    await db.post.create({
      data: {
        userId: user.id,
        caption: "Idé til neste kampanje (utkast)",
        status: "DRAFT",
        targets: { create: [{ platform: "x" }] },
      },
    });
  }
  console.log(`Seed ferdig. Logg inn med ${email} / demo1234`);
}

main().finally(() => db.$disconnect());
