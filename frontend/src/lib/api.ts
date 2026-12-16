import { readCookie } from "@/lib/utils";

export class ApiError extends Error {
  status: number;
  retryAfter: number | null;

  constructor(status: number, message: string, retryAfter: number | null = null) {
    super(message);
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

function retrySeconds(response: Response): number | null {
  const raw = response.headers.get("Retry-After");
  if (!raw) return null;
  const value = Number(raw);
  return Number.isFinite(value) && value > 0 ? Math.ceil(value) : null;
}

async function fail(response: Response, fallback: string): Promise<never> {
  const payload = (await response.json().catch(() => null)) as { error?: { message?: string } } | null;
  throw new ApiError(response.status, payload?.error?.message ?? fallback, retrySeconds(response));
}

function wait(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function send(path: string, init: RequestInit, attempt = 0): Promise<Response> {
  try {
    const response = await fetch(`/api/v1${path}`, { ...init, credentials: "include" });
    if (attempt < 1 && response.status === 503) {
      await wait(1_500);
      return send(path, init, attempt + 1);
    }
    return response;
  } catch {
    if (attempt < 1) {
      await wait(1_500);
      return send(path, init, attempt + 1);
    }
    throw new ApiError(0, "The network request failed. Check your connection and try again.");
  }
}

type PreparedUpload = {
  mode: "proxy" | "direct";
  intent_id?: string;
  url?: string;
  headers?: Record<string, string>;
};

export async function uploadAttachment<T>(incidentId: string, file: File): Promise<T> {
  const prepared = await api<PreparedUpload>(`/incidents/${incidentId}/uploads/prepare`, {
    method: "POST",
    body: JSON.stringify({
      filename: file.name,
      media_type: file.type || "application/octet-stream",
      size_bytes: file.size,
    }),
  });
  if (prepared.mode !== "direct" || !prepared.url || !prepared.intent_id) {
    return upload<T>(`/incidents/${incidentId}/attachments`, file);
  }
  let stored: Response;
  try {
    stored = await fetch(prepared.url, { method: "PUT", headers: prepared.headers, body: file });
  } catch {
    throw new ApiError(0, "The file store could not be reached. Try the upload again.");
  }
  if (!stored.ok) throw new ApiError(stored.status, "The file store rejected the upload. Try again.");
  return api<T>(`/incidents/${incidentId}/uploads/complete`, {
    method: "POST",
    body: JSON.stringify({ intent_id: prepared.intent_id }),
  });
}

export async function upload<T>(path: string, file: File): Promise<T> {
  const headers = new Headers();
  const csrf = readCookie("so_csrf");
  if (csrf) headers.set("x-csrf-token", csrf);
  const body = new FormData();
  body.append("file", file);
  const response = await send(path, { method: "POST", headers, body });
  if (!response.ok) await fail(response, "Upload failed");
  return (await response.json()) as T;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("content-type")) {
    headers.set("content-type", "application/json");
  }
  const csrf = readCookie("so_csrf");
  if (csrf) headers.set("x-csrf-token", csrf);
  const response = await send(path, { ...init, headers });
  if (!response.ok) await fail(response, "Request failed");
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
