import type { NextAuthOptions } from "next-auth";
import { getServerSession } from "next-auth";
import CredentialsProvider from "next-auth/providers/credentials";
import bcrypt from "bcryptjs";
import { redirect } from "next/navigation";
import { db } from "@/lib/db";
import { rateLimit } from "@/lib/rate-limit";

export const authOptions: NextAuthOptions = {
  session: { strategy: "jwt" },
  pages: { signIn: "/login" },
  providers: [
    CredentialsProvider({
      name: "Email",
      credentials: {
        email: { label: "Email", type: "email" },
        password: { label: "Password", type: "password" },
      },
      async authorize(credentials, req) {
        const email = credentials?.email?.toLowerCase().trim();
        const password = credentials?.password;
        if (!email || !password) return null;
        const fwd = req?.headers?.["x-forwarded-for"];
        const ip = (Array.isArray(fwd) ? fwd[0] : fwd)?.split(",")[0]?.trim() || "unknown";
        // Slow down password guessing: per account and per IP.
        if (!(await rateLimit(`login:email:${email}`, 10, 15 * 60)) || !(await rateLimit(`login:ip:${ip}`, 30, 15 * 60))) {
          throw new Error("Too many attempts. Wait 15 minutes and try again.");
        }
        const user = await db.user.findUnique({ where: { email } });
        if (!user) return null;
        const ok = await bcrypt.compare(password, user.passwordHash);
        if (!ok) return null;
        return { id: user.id, email: user.email, name: user.name, sv: user.sessionVersion };
      },
    }),
  ],
  callbacks: {
    async jwt({ token, user, trigger, session }) {
      if (user) {
        token.uid = user.id;
        token.sv = (user as { sv?: number }).sv ?? 0;
        return token;
      }
      if (!token.uid) return token;
      // Drop sessions of deleted users and sessions issued before a password reset.
      const u = await db.user.findUnique({ where: { id: token.uid as string }, select: { sessionVersion: true, name: true } });
      if (!u || u.sessionVersion !== (token.sv ?? 0)) return {} as typeof token;
      if (trigger === "update" && session) token.name = u.name;
      return token;
    },
    async session({ session, token }) {
      if (!token.uid) return { ...session, user: undefined } as unknown as typeof session;
      if (session.user) {
        session.user.id = token.uid as string;
        session.user.name = (token.name as string | null | undefined) ?? session.user.name;
      }
      return session;
    },
  },
};

export function getSession() {
  return getServerSession(authOptions);
}

/** For server components/actions: returns the user or redirects to /login. */
export async function requireUser() {
  const session = await getSession();
  if (!session?.user?.id) redirect("/login");
  return session.user as { id: string; email?: string | null; name?: string | null };
}

/** For route handlers: returns the user id or null. */
export async function getUserId() {
  const session = await getSession();
  return session?.user?.id ?? null;
}
