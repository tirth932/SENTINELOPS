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

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(`/api/v1${path}`, { ...init, credentials: "include" });
  } catch {
    throw new ApiError(0, "The network request failed. Check your connection and try again.");
  }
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
