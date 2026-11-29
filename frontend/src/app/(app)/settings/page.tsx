"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTheme } from "next-themes";
import { useState } from "react";
import { toast } from "sonner";
import { PageIntro } from "@/components/app/page-intro";
import { Button, Card, Input, Label } from "@/components/ui";
import { api } from "@/lib/api";
import { modelExplanation } from "@/lib/copy";
import type { User } from "@/lib/types";

type Settings = {
  user: User;
  llm: { requested: string; active: string; model: string; key_configured: boolean };
  embedding_backend: string;
  environment: string;
  note: string;
};

export default function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["settings"], queryFn: () => api<Settings>("/settings") });
  const user = query.data?.user;
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [synced, setSynced] = useState("");
  const [showCurrent, setShowCurrent] = useState(true);
  const [showNext, setShowNext] = useState(false);
  if (user && synced !== `${user.email}:${user.name}`) {
    setSynced(`${user.email}:${user.name}`);
    setName(user.name);
    setEmail(user.email);
  }
  const profile = useMutation({
    mutationFn: () => api("/auth/me", { method: "PATCH", body: JSON.stringify({ name, email }) }),
    onSuccess: () => {
      toast.success("Profile updated");
      void client.invalidateQueries({ queryKey: ["settings"] });
      void client.invalidateQueries({ queryKey: ["me"] });
    },
    onError: (error: Error) => toast.error(error.message),
  });
  const password = useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) => api("/auth/password", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: () => toast.success("Password updated"),
    onError: (error: Error) => toast.error(error.message),
  });
  const data = query.data;

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div>
        <h1 className="text-3xl font-semibold tracking-[-0.03em]">Settings</h1>
        <PageIntro id="settings" />
      </div>
      <Card>
        <h2 className="font-medium">Appearance</h2>
        <div className="mt-3 flex gap-2">
          <Button variant={theme === "dark" ? "primary" : "quiet"} onClick={() => setTheme("dark")}>
            Dark
          </Button>
          <Button variant={theme === "light" ? "primary" : "quiet"} onClick={() => setTheme("light")}>
            Light
          </Button>
        </div>
      </Card>
      <Card>
        <h2 className="font-medium">Profile</h2>
        <p className="mt-1 text-sm text-muted">{data?.user.organization}</p>
        <form
          className="mt-3 grid gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            profile.mutate();
          }}
        >
          <div>
            <Label htmlFor="email">Email</Label>
            <Input id="email" name="email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
          </div>
          <div>
            <Label htmlFor="name">Name</Label>
            <Input id="name" name="name" autoComplete="name" required minLength={2} value={name} onChange={(event) => setName(event.target.value)} />
          </div>
          <Button type="submit" variant="quiet" className="w-fit">
            Save profile
          </Button>
        </form>
      </Card>
      <Card>
        <h2 className="font-medium">Security</h2>
        <form
          className="mt-3 grid gap-3 md:grid-cols-2"
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            password.mutate({
              current_password: String(form.get("current")),
              new_password: String(form.get("next")),
            });
            event.currentTarget.reset();
          }}
        >
          <div>
            <Label htmlFor="current">Current password</Label>
            <div className="flex gap-2">
              <Input
                id="current"
                name="current"
                autoComplete="off"
                type={showCurrent ? "text" : "password"}
                required
                spellCheck={false}
                className="bg-surface-2 text-text"
                style={{
                  WebkitTextFillColor: theme === "light" ? "#0b1220" : "#e6eaf2",
                  color: theme === "light" ? "#0b1220" : "#e6eaf2",
                  caretColor: theme === "light" ? "#0b1220" : "#e6eaf2",
                }}
              />
              <Button type="button" variant="quiet" onClick={() => setShowCurrent((value) => !value)} aria-label={showCurrent ? "Hide current password" : "Show current password"}>
                {showCurrent ? "Hide" : "Show"}
              </Button>
            </div>
          </div>
          <div>
            <Label htmlFor="next">New password</Label>
            <div className="flex gap-2">
              <Input id="next" name="next" type={showNext ? "text" : "password"} minLength={10} required />
              <Button type="button" variant="quiet" onClick={() => setShowNext((value) => !value)} aria-label={showNext ? "Hide new password" : "Show new password"}>
                {showNext ? "Hide" : "Show"}
              </Button>
            </div>
          </div>
          <Button type="submit" variant="quiet">
            Change password
          </Button>
        </form>
      </Card>
      <Card>
        <h2 className="font-medium">Narrator</h2>
        <p className="mt-2 text-sm">{modelExplanation(data?.llm.active, data?.llm.model).title}</p>
        <p className="text-sm text-muted">{modelExplanation(data?.llm.active, data?.llm.model).body}</p>
        <p className="mt-2 text-sm text-muted">A key is never shown on this page.</p>
        <p className="mt-2 text-sm text-muted">
          {data ? `Embeddings: ${data.embedding_backend}. Environment: ${data.environment}.` : "Loading environment details."}
        </p>
        <p className="mt-2 text-sm text-muted">{data?.note}</p>
      </Card>
    </div>
  );
}
