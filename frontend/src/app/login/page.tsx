"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AuthSplit } from "@/components/app/auth-split";
import { Button, Card, Input, Label } from "@/components/ui";
import { api } from "@/lib/api";

export default function LoginPage() {
  return (
    <Suspense fallback={<p className="p-8 text-sm text-muted">Loading sign in…</p>}>
      <LoginForm />
    </Suspense>
  );
}

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const demo = params.get("demo") === "1";
  const [email, setEmail] = useState(demo ? "demo@sentinelops.dev" : "");
  const [password, setPassword] = useState(demo ? "SentinelDemo!2026" : "");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError("");
    try {
      await api("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      router.replace(params.get("next") || "/dashboard");
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in failed");
    } finally {
      setPending(false);
    }
  }

  return (
    <AuthSplit>
      <Card className="w-full">
        <h1 className="text-2xl font-semibold tracking-[-0.03em]">Sign in</h1>
        <p className="mt-1 mb-4 text-sm text-muted">Demo seed: demo@sentinelops.dev / SentinelDemo!2026</p>
        <form onSubmit={onSubmit} className="space-y-3">
          <div>
            <Label htmlFor="email">Email</Label>
            <Input id="email" name="email" type="email" autoComplete="username" required value={email} onChange={(event) => setEmail(event.target.value)} />
          </div>
          <div>
            <Label htmlFor="password">Password</Label>
            <div className="flex gap-2">
              <Input id="password" name="password" type={show ? "text" : "password"} autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} />
              <Button type="button" variant="quiet" onClick={() => setShow((value) => !value)} aria-label={show ? "Hide password" : "Show password"}>
                {show ? "Hide" : "Show"}
              </Button>
            </div>
          </div>
          {error ? <p className="text-sm text-critical">{error}</p> : null}
          <Button type="button" variant="quiet" className="w-full" onClick={() => { setEmail("demo@sentinelops.dev"); setPassword("SentinelDemo!2026"); }}>
            Use demo credentials
          </Button>
          <Button type="submit" className="w-full" disabled={pending}>
            {pending ? "Signing in" : "Sign in"}
          </Button>
        </form>
        <p className="mt-4 text-sm text-muted">
          No account? <Link href="/register" className="text-accent">Create account</Link>
        </p>
      </Card>
    </AuthSplit>
  );
}
