"use client";

import { useEffect } from "react";
import { Button, Card } from "@/components/ui";

export default function AppError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <Card>
      <h1 className="text-lg font-semibold">This page failed to render</h1>
      <p className="mt-2 text-sm text-muted">The error stayed in the app shell. Retry the view or return to the command center.</p>
      <Button className="mt-4" onClick={() => reset()}>
        Try again
      </Button>
    </Card>
  );
}
