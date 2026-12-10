import { NextRequest, NextResponse } from "next/server";

import { EVENT_PROXY_TIMEOUT_MS, apiUrl, proxyUnavailable } from "@/lib/internal-api";

export const maxDuration = 60;

export async function GET(request: NextRequest, context: { params: Promise<{ incidentId: string }> }) {
  const { incidentId } = await context.params;
  const requestId = request.headers.get("x-request-id") || crypto.randomUUID().replaceAll("-", "");
  const incoming = new URL(request.url);
  let target: string;
  try {
    target = apiUrl(request.url, `/api/v1/incidents/${incidentId}/events${incoming.search}`);
  } catch {
    const unavailable = proxyUnavailable(requestId);
    return NextResponse.json(unavailable.body, { status: unavailable.status, headers: unavailable.headers });
  }
  const headers = new Headers();
  headers.set("x-request-id", requestId);
  headers.set("x-correlation-id", request.headers.get("x-correlation-id") || requestId);
  headers.set("accept", "text/event-stream");
  const cookie = request.headers.get("cookie");
  if (cookie) headers.set("cookie", cookie);
  const lastEvent = request.headers.get("last-event-id");
  if (lastEvent) headers.set("last-event-id", lastEvent);
  let response: Response;
  try {
    response = await fetch(target, {
      method: "GET",
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(EVENT_PROXY_TIMEOUT_MS),
    });
  } catch {
    const unavailable = proxyUnavailable(requestId);
    return NextResponse.json(unavailable.body, { status: unavailable.status, headers: unavailable.headers });
  }
  const outbound = new Headers();
  outbound.set("content-type", response.headers.get("content-type") || "text/event-stream");
  outbound.set("cache-control", "no-cache, no-transform");
  outbound.set("x-accel-buffering", "no");
  outbound.set("x-request-id", response.headers.get("x-request-id") || requestId);
  return new NextResponse(response.body, { status: response.status, headers: outbound });
}
