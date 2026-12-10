import { NextRequest, NextResponse } from "next/server";

import { API_PROXY_TIMEOUT_MS, unavailableProxyResponse } from "@/lib/proxy-error";
import { apiUrl } from "@/lib/internal-api";

function fail(requestId: string, correlationId: string) {
  const unavailable = unavailableProxyResponse();
  return NextResponse.json(unavailable.body, {
    status: unavailable.status,
    headers: {
      "retry-after": unavailable.retryAfter,
      "x-request-id": requestId,
      "x-correlation-id": correlationId,
    },
  });
}

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const incoming = new URL(request.url);
  const requestId = request.headers.get("x-request-id") || crypto.randomUUID().replaceAll("-", "");
  const correlationId = request.headers.get("x-correlation-id") || requestId;
  let target: string;
  try {
    target = apiUrl(request.url, `/api/v1/${path.join("/")}${incoming.search}`);
  } catch {
    return fail(requestId, correlationId);
  }
  const headers = new Headers();
  headers.set("x-request-id", requestId);
  headers.set("x-correlation-id", correlationId);
  const cookie = request.headers.get("cookie");
  if (cookie) headers.set("cookie", cookie);
  const csrf = request.headers.get("x-csrf-token");
  if (csrf) headers.set("x-csrf-token", csrf);
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  headers.set("accept", request.headers.get("accept") ?? "*/*");
  let response: Response;
  try {
    response = await fetch(target, {
      method: request.method,
      headers,
      body: request.method === "GET" || request.method === "HEAD" ? undefined : await request.arrayBuffer(),
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.timeout(API_PROXY_TIMEOUT_MS),
    });
  } catch {
    return fail(requestId, correlationId);
  }
  const outbound = new Headers();
  const type = response.headers.get("content-type");
  if (type) outbound.set("content-type", type);
  const outgoing = new NextResponse(response.body, { status: response.status, headers: outbound });
  outgoing.headers.set("x-request-id", response.headers.get("x-request-id") || requestId);
  outgoing.headers.set("x-correlation-id", response.headers.get("x-correlation-id") || correlationId);
  const cookies = response.headers.getSetCookie();
  for (const cookieValue of cookies) {
    outgoing.headers.append("set-cookie", cookieValue);
  }
  return outgoing;
}

export const GET = proxy;
export const POST = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
