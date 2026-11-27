"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AuthSplit } from "@/components/app/auth-split";
import { Button, Card, Input, Label } from "@/components/ui";
import { api } from "@/lib/api";

export default function RegisterPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [show, setShow] = useState(false);
  const [password, setPassword] = useState("");

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError("");
    const form = new FormData(event.currentTarget);
    if (password.length < 10) {
      setError("Use at least 10 characters.");
      setPending(false);
      return;
    }
    try {
      await api("/auth/register", {
        method: "POST",
        body: JSON.stringify({
          name: form.get("name"),
          email: form.get("email"),
          password,
        }),
      });
      router.replace("/dashboard");
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the account");
    } finally {
      setPending(false);
    }
  }

  return (
    <AuthSplit>
      <Card className="w-full">
        <h1 className="mb-4 text-2xl font-semibold tracking-[-0.03em]">Create account</h1>
        <form onSubmit={onSubmit} className="space-y-3">
          <div>
            <Label htmlFor="name">Name</Label>
            <Input id="name" name="name" required minLength={2} />
          </div>
          <div>
            <Label htmlFor="email">Email</Label>
            <Input id="email" name="email" type="email" autoComplete="username" required />
          </div>
          <div>
            <Label htmlFor="password">Password</Label>
            <div className="flex gap-2">
              <Input id="password" name="password" type={show ? "text" : "password"} autoComplete="new-password" required minLength={10} value={password} onChange={(event) => setPassword(event.target.value)} />
              <Button type="button" variant="quiet" aria-label={show ? "Hide password" : "Show password"} onClick={() => setShow((value) => !value)}>
                {show ? "Hide" : "Show"}
              </Button>
            </div>
            {password.length > 0 && password.length < 10 ? <p className="mt-1 text-xs text-critical">Use at least 10 characters.</p> : null}
          </div>
          {error ? <p className="text-sm text-critical">{error}</p> : null}
          <Button type="submit" className="w-full" disabled={pending}>
            {pending ? "Creating account" : "Create account"}
          </Button>
        </form>
        <p className="mt-4 text-sm text-muted">
          Already registered? <Link href="/login" className="text-accent">Sign in</Link>
        </p>
      </Card>
    </AuthSplit>
  );
}
