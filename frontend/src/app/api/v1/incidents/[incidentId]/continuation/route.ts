import { NextRequest, NextResponse } from "next/server";

import { unavailableProxyResponse } from "@/lib/proxy-error";

export const maxDuration = 300;
const CONTINUATION_TIMEOUT_MS = 240_000;

function apiBase(): string {
  const configured = process.env.API_INTERNAL_URL?.trim();
  if (!configured) return "http://localhost:8000";
  return configured.replace(/\/$/, "");
}

export async function POST(request: NextRequest, context: { params: Promise<{ incidentId: string }> }) {
  const { incidentId } = await context.params;
  const target = `${apiBase()}/api/v1/incidents/${incidentId}/continuation`;
  const headers = new Headers();
  const requestId = request.headers.get("x-request-id") || crypto.randomUUID().replaceAll("-", "");
  headers.set("x-request-id", requestId);
  headers.set("x-correlation-id", request.headers.get("x-correlation-id") || requestId);
  const cookie = request.headers.get("cookie");
  if (cookie) headers.set("cookie", cookie);
  const csrf = request.headers.get("x-csrf-token");
  if (csrf) headers.set("x-csrf-token", csrf);
  headers.set("content-type", "application/json");
  headers.set("accept", request.headers.get("accept") ?? "application/json");
  let response: Response;
  try {
    response = await fetch(target, {
      method: "POST",
      headers,
      body: await request.arrayBuffer(),
      cache: "no-store",
      signal: AbortSignal.timeout(CONTINUATION_TIMEOUT_MS),
    });
  } catch {
    const unavailable = unavailableProxyResponse();
    return NextResponse.json(unavailable.body, {
      status: unavailable.status,
      headers: { "retry-after": unavailable.retryAfter, "x-request-id": requestId },
    });
  }
  const outbound = new Headers();
  const type = response.headers.get("content-type");
  if (type) outbound.set("content-type", type);
  const retry = response.headers.get("retry-after");
  if (retry) outbound.set("retry-after", retry);
  outbound.set("x-request-id", response.headers.get("x-request-id") || requestId);
  return new NextResponse(response.body, { status: response.status, headers: outbound });
}
