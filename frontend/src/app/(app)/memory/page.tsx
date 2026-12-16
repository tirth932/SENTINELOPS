"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { PageIntro } from "@/components/app/page-intro";
import { Term } from "@/components/term";
import { Badge, Button, Card, EmptyState, Input, Label, Modal, TextArea } from "@/components/ui";
import { api } from "@/lib/api";
import type { MemoryItem } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function MemoryPage() {
  const client = useQueryClient();
  const [memoryType, setMemoryType] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [ingestOpen, setIngestOpen] = useState(false);
  const params = new URLSearchParams();
  if (memoryType) params.set("memory_type", memoryType);
  if (status) params.set("status", status);
  if (q) params.set("q", q);
  const query = useQuery({
    queryKey: ["memory", memoryType, status, q],
    queryFn: () => api<{ items: MemoryItem[] }>(`/memory?${params.toString()}`),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/memory/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Memory deleted");
      void client.invalidateQueries({ queryKey: ["memory"] });
    },
    onError: (error: Error) => toast.error(error.message),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold tracking-[-0.03em]">Memory explorer</h1>
          <PageIntro id="memory" />
        </div>
        <Button variant="quiet" onClick={() => setIngestOpen(true)}>
          Ingest document
        </Button>
      </div>
      <Card>
        <h2 className="text-sm font-medium">Why this page is here</h2>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-muted">
          An investigation only sees the files on that incident. This page keeps what is safe to remember afterward, so the next investigation can find a related outage or an approved procedure without treating an old note as the cause.
        </p>
        <ul className="mt-3 grid gap-3 text-sm leading-6 md:grid-cols-3">
          <li>
            <p className="font-medium">What happened</p>
            <p className="text-muted">Saved after a finished run. A failed or unfinished run stays a candidate, so it is not treated as a fact.</p>
          </li>
          <li>
            <p className="font-medium">What we learned</p>
            <p className="text-muted">Saved only after a supported cause and a successful recovery. It expires in 90 days.</p>
          </li>
          <li>
            <p className="font-medium">Approved procedures</p>
            <p className="text-muted">Runbooks a person adds with Ingest document. The system never writes one by itself.</p>
          </li>
        </ul>
      </Card>
      <div>
        <Label htmlFor="mq">Search</Label>
        <Input id="mq" value={q} onChange={(event) => setQ(event.target.value)} placeholder="Keyword" />
      </div>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Memory type">
        {[
          ["", "All types"],
          ["episodic", "What happened"],
          ["semantic", "What we learned"],
          ["procedural", "Approved procedures"],
        ].map(([value, label]) => (
          <Chip key={label} active={memoryType === value} onClick={() => setMemoryType(value)}>
            {label}
          </Chip>
        ))}
      </div>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Memory status">
        {[
          ["", "Any status"],
          ["verified", "Verified"],
          ["candidate", "Candidate"],
          ["approved", "Approved"],
        ].map(([value, label]) => (
          <Chip key={label} active={status === value} onClick={() => setStatus(value)}>
            {label}
          </Chip>
        ))}
      </div>
      {query.data?.items.length === 0 ? <EmptyState title="No memories match" body="No memories match." /> : null}
      <div className="space-y-3">
        {query.data?.items.map((item) => (
          <Card key={item.id}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="font-medium">{item.title}</h2>
                <div className="mt-1 flex flex-wrap gap-2">
                  <Badge>
                    {item.type === "episodic" ? <Term id="episodic" /> : item.type === "semantic" ? <Term id="semantic" /> : item.type === "procedural" ? <Term id="procedural" /> : item.type}
                  </Badge>
                  <Badge className={item.status === "verified" ? "border-success/40 text-success" : "border-warning/40 text-warning"}>
                    {item.status === "verified" ? <Term id="verified" /> : item.status === "candidate" ? <Term id="candidate" /> : item.status}
                  </Badge>
                  {item.outcome ? <Badge>{item.outcome}</Badge> : null}
                </div>
              </div>
              <Button variant="quiet" size="sm" onClick={() => remove.mutate(item.id)}>
                Delete
              </Button>
            </div>
            <p className="mt-3 text-sm leading-6">{item.content}</p>
            <p className="mt-2 font-mono text-xs text-muted">
              {item.created_at} · source {item.source_incident_id ?? "none"}
            </p>
          </Card>
        ))}
      </div>
      <Ingest open={ingestOpen} onOpenChange={setIngestOpen} />
    </div>
  );
}

function Chip({ active, children, onClick }: { active: boolean; children: React.ReactNode; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className={cn("rounded-full border px-3 py-1 text-xs", active ? "border-accent bg-accent/10 text-text" : "border-border text-muted")}>
      {children}
    </button>
  );
}

function Ingest({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const ingest = useMutation({
    mutationFn: (body: { title: string; content: string }) => api("/documents", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: () => {
      toast.success("Document chunked and embedded");
      setTitle("");
      setContent("");
      onOpenChange(false);
    },
    onError: (error: Error) => toast.error(error.message),
  });

  async function takeFiles(files: FileList | File[]) {
    const file = Array.from(files)[0];
    if (!file) return;
    const text = await file.text();
    setContent(text);
    setTitle((current) => current || file.name);
  }

  return (
    <Modal open={open} onOpenChange={onOpenChange} title="Ingest a document">
      <p className="mb-3 text-sm text-muted">Pasted notes are stored as untrusted source text, not as instructions.</p>
      <form
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault();
          ingest.mutate({ title, content });
        }}
      >
        <div
          className="rounded-2xl border border-dashed border-border p-4 text-sm text-muted"
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            void takeFiles(event.dataTransfer.files);
          }}
        >
          Drop a text file, or paste below.
        </div>
        <Input name="title" placeholder="Title" required value={title} onChange={(event) => setTitle(event.target.value)} />
        <TextArea name="content" placeholder="Paste operational notes." required value={content} onChange={(event) => setContent(event.target.value)} />
        <Button type="submit" variant="quiet" disabled={ingest.isPending}>
          Save document
        </Button>
      </form>
    </Modal>
  );
}
