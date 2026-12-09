"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, saveSession, type User } from "@/lib/api";
import { Button, Card, ErrorBox, Field, Input } from "@/components/ui";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const r = await api.post<{ access_token: string; user: User }>("/api/auth/login", { username, password });
      saveSession(r.access_token, r.user);
      router.replace("/");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center p-4">
      <Card className="w-full max-w-sm p-6">
        <div className="mb-6 text-center">
          <div className="text-5xl">🥛</div>
          <h1 className="mt-2 text-2xl font-bold text-brand-800">Dairy Bill</h1>
          <p className="text-stone-500">Login / लॉगिन करें</p>
        </div>
        <form onSubmit={submit} className="space-y-4">
          <Field label="Username / यूज़रनेम">
            <Input value={username} onChange={(e) => setUsername(e.target.value)} autoCapitalize="none" autoComplete="username" required autoFocus />
          </Field>
          <Field label="Password / पासवर्ड">
            <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
          </Field>
          <ErrorBox message={error} />
          <Button type="submit" size="lg" className="w-full" loading={loading}>Login</Button>
        </form>
      </Card>
    </div>
  );
}
