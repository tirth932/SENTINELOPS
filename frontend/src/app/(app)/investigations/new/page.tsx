"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { toast } from "sonner";
import { z } from "zod";
import { Button, Card, Input, Label, TextArea } from "@/components/ui";
import { api, upload } from "@/lib/api";

const labels: Record<string, string> = {
  title: "Title",
  description: "What is going wrong?",
  environment: "Environment",
  endpoint: "URL or endpoint",
  expected_behavior: "Expected",
  actual_behavior: "Actual",
  impact: "Impact",
  notes: "Notes",
};

const fieldOrder = ["title", "description", "environment", "endpoint", "expected_behavior", "actual_behavior", "impact", "notes"];
const optionalFields = new Set(["environment", "endpoint", "expected_behavior", "actual_behavior", "impact", "notes"]);

const schema = z.object({
  title: z.string().trim().min(3, "Add a title. A photo alone is not enough.").max(240, "Title must be 240 characters or fewer."),
  description: z
    .string()
    .trim()
    .min(8, "Describe the problem in at least a sentence. A photo alone is not enough.")
    .max(8000, "Description must be 8,000 characters or fewer."),
  environment: z.string().max(100),
  expected_behavior: z.string().max(4000),
  actual_behavior: z.string().max(4000),
  impact: z.string().max(4000),
  endpoint: z.string().max(400),
  notes: z.string().max(4000),
});

type FormValues = z.infer<typeof schema>;

function fieldErrors(error: z.ZodError, values: FormValues): Record<string, string> {
  const next: Record<string, string> = {};
  for (const issue of error.issues) {
    const key = String(issue.path[0] ?? "");
    if (!key || next[key]) continue;
    const label = labels[key] ?? "This field";
    if (issue.code === "too_big") {
      const limit = typeof issue.maximum === "number" ? issue.maximum : issue.maximum;
      const length = values[key as keyof FormValues]?.trim().length ?? 0;
      next[key] = `${label} is ${length} characters. Keep it to ${limit}.`;
    } else {
      next[key] = issue.message;
    }
  }
  return next;
}

export default function NewInvestigationPage() {
  const router = useRouter();
  const fileInput = useRef<HTMLInputElement>(null);
  const filesRef = useRef<File[]>([]);
  const focusId = useRef<string | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [context, setContext] = useState(false);
  useEffect(() => {
    const id = focusId.current;
    if (!id) return;
    const node = document.getElementById(id);
    if (!node) return;
    focusId.current = null;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    node.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
    if (node instanceof HTMLElement) node.focus({ preventScroll: true });
  }, [errors, context]);
  const create = useMutation({
    mutationFn: async (values: FormValues) => {
      const chosen = filesRef.current;
      for (const file of chosen) {
        await upload("/uploads/check", file);
      }
      const created = await api<{ id: string }>("/incidents", {
        method: "POST",
        body: JSON.stringify({ ...values, attachment_count: chosen.length, severity: "medium" }),
      });
      try {
        for (const file of chosen) {
          await upload(`/incidents/${created.id}/attachments`, file);
        }
      } catch (error) {
        await api(`/incidents/${created.id}`, { method: "DELETE" }).catch(() => undefined);
        throw error;
      }
      return created.id;
    },
    onSuccess: (id) => {
      toast.success("Investigation opened");
      router.push(`/incidents/${id}`);
    },
    onError: (error: Error) => {
      setErrors((current) => ({ ...current, files: error.message }));
      toast.error(error.message);
    },
  });

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div>
        <h1 className="text-3xl font-semibold tracking-[-0.03em]">New investigation</h1>
        <p className="mt-1 text-sm text-muted">A title and a description are required. A photo is optional and is not enough on its own.</p>
      </div>
      <Card>
        <form
          className="flex flex-col gap-5"
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            const values: FormValues = {
              title: String(form.get("title") || ""),
              description: String(form.get("description") || ""),
              environment: String(form.get("environment") || ""),
              expected_behavior: String(form.get("expected_behavior") || ""),
              actual_behavior: String(form.get("actual_behavior") || ""),
              impact: String(form.get("impact") || ""),
              endpoint: String(form.get("endpoint") || ""),
              notes: String(form.get("notes") || ""),
            };
            const parsed = schema.safeParse(values);
            if (!parsed.success) {
              const next = fieldErrors(parsed.error, values);
              const first = fieldOrder.find((name) => next[name]) ?? null;
              if (first && optionalFields.has(first)) setContext(true);
              focusId.current = first;
              setErrors(next);
              toast.error(first ? next[first] : "Check the form.");
              return;
            }
            setErrors({});
            create.mutate(values);
          }}
        >
          <div className="flex flex-col gap-2">
            <Label htmlFor="title">Title</Label>
            <Input id="title" name="title" aria-required="true" aria-invalid={errors.title ? true : undefined} aria-describedby={errors.title ? "title-error" : undefined} placeholder="Checkout fails after the panel certificate change" style={invalidStyle(Boolean(errors.title))} />
            {errors.title ? <FieldError id="title-error" message={errors.title} /> : null}
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="description">What is going wrong?</Label>
            <TextArea id="description" name="description" aria-required="true" aria-invalid={errors.description ? true : undefined} aria-describedby={errors.description ? "description-error" : undefined} className="min-h-40" placeholder="Checkout returns 500 after the last deploy. Payments cannot reach cache." style={invalidStyle(Boolean(errors.description))} />
            {errors.description ? <FieldError id="description-error" message={errors.description} /> : null}
          </div>
          <div
            className="flex flex-col gap-3 rounded-2xl border border-dashed border-border bg-bg/40 p-4"
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => {
              event.preventDefault();
              const next = [...filesRef.current, ...Array.from(event.dataTransfer.files)];
              filesRef.current = next;
              setFiles(next);
            }}
            onPaste={(event) => {
              const pasted = Array.from(event.clipboardData.files);
              if (!pasted.length) return;
              const next = [...filesRef.current, ...pasted];
              filesRef.current = next;
              setFiles(next);
            }}
          >
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <Label htmlFor="files">Evidence</Label>
                <p className="text-xs leading-5 text-muted">Optional. Drop, paste, or choose JPEG, PNG, WEBP, PDF, text, log, CSV, JSON, or YAML. 10 MB max. A photo does not replace the title or description.</p>
              </div>
              <Button type="button" variant="quiet" className="w-full shrink-0 sm:w-auto" disabled={create.isPending} onClick={() => fileInput.current?.click()}>
                Choose files
              </Button>
            </div>
            <input
              ref={fileInput}
              id="files"
              type="file"
              multiple
              className="sr-only"
              disabled={create.isPending}
              onChange={(event) => {
                const next = [...filesRef.current, ...Array.from(event.target.files ?? [])];
                filesRef.current = next;
                setFiles(next);
                event.target.value = "";
              }}
            />
            {files.length > 0 ? (
              <ul className="flex flex-col gap-2 border-t border-border pt-3">
                {files.map((file, index) => (
                  <li key={`${file.name}-${index}`} className="flex items-center justify-between gap-3 text-sm">
                    <span className="min-w-0 truncate">{file.name}</span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="shrink-0"
                      onClick={() => {
                        const next = filesRef.current.filter((_, item) => item !== index);
                        filesRef.current = next;
                        setFiles(next);
                        setErrors((current) => {
                          const rest = { ...current };
                          delete rest.files;
                          return rest;
                        });
                      }}
                    >
                      Remove
                    </Button>
                  </li>
                ))}
              </ul>
            ) : null}
            {errors.files ? <FieldError id="files-error" message={errors.files} /> : null}
          </div>
          {context ? (
            <div className="grid gap-4 md:grid-cols-2">
              <Field name="environment" label="Environment" error={errors.environment} />
              <Field name="endpoint" label="URL or endpoint" error={errors.endpoint} />
              <Field name="expected_behavior" label="Expected" area error={errors.expected_behavior} />
              <Field name="actual_behavior" label="Actual" area error={errors.actual_behavior} />
              <Field name="impact" label="Impact" area error={errors.impact} />
              <Field name="notes" label="Notes" area error={errors.notes} />
            </div>
          ) : null}
          <div className="flex flex-col gap-3 border-t border-border pt-4 sm:flex-row sm:items-center sm:justify-between">
            <Button type="button" variant="quiet" className="w-full sm:w-auto" onClick={() => setContext((value) => !value)}>
              {context ? "Hide optional context" : "Add optional context"}
            </Button>
            <Button type="submit" className="w-full sm:w-auto" disabled={create.isPending}>
              Open investigation
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}

function invalidStyle(invalid: boolean): CSSProperties | undefined {
  if (!invalid) return undefined;
  return { borderColor: "var(--critical)", boxShadow: "0 0 0 1px var(--critical)" };
}

function FieldError({ id, message }: { id: string; message: string }) {
  return (
    <p id={id} role="alert" className="text-sm font-medium text-critical">
      {message}
    </p>
  );
}

function Field({ name, label, area, error }: { name: string; label: string; area?: boolean; error?: string }) {
  const invalid = Boolean(error);
  const describedBy = invalid ? `${name}-error` : undefined;
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={name}>{label}</Label>
      {area ? (
        <TextArea id={name} name={name} aria-invalid={invalid || undefined} aria-describedby={describedBy} style={invalidStyle(invalid)} />
      ) : (
        <Input id={name} name={name} aria-invalid={invalid || undefined} aria-describedby={describedBy} style={invalidStyle(invalid)} />
      )}
      {error ? <FieldError id={`${name}-error`} message={error} /> : null}
    </div>
  );
}
