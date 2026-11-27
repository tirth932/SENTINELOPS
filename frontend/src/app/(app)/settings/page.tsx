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
  const [name, setName] = useState("");
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNext, setShowNext] = useState(false);
  const profile = useMutation({
    mutationFn: () => api("/auth/me", { method: "PATCH", body: JSON.stringify({ name: name || query.data?.user.name }) }),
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
        <p className="mt-1 text-sm text-muted">
          {data?.user.email} · {data?.user.organization}
        </p>
        <form
          className="mt-3 flex flex-wrap gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            profile.mutate();
          }}
        >
          <Input name="name" value={name} placeholder={data?.user.name} onChange={(event) => setName(event.target.value)} />
          <Button type="submit" variant="quiet">
            Save name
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
              <Input id="current" name="current" type={showCurrent ? "text" : "password"} required />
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
