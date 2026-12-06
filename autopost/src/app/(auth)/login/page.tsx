import { LoginForm } from "./login-form";

const notices: Record<string, string> = {
  registered: "Account created! We've sent you an email to confirm your address – you can sign in right away.",
  reset: "Password updated. Sign in with your new password.",
  password: "Password changed. You've been signed out everywhere – sign in again with the new one.",
};

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { registered, notice } = await searchParams;
  const key = registered === "1" ? "registered" : typeof notice === "string" ? notice : "";
  return <LoginForm notice={notices[key]} />;
}
