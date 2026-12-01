import { NextRequest, NextResponse } from "next/server";

const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const incoming = new URL(request.url);
  const target = `${API}/api/v1/${path.join("/")}${incoming.search}`;
  const headers = new Headers();
  const requestId = request.headers.get("x-request-id") || crypto.randomUUID().replaceAll("-", "");
  const correlationId = request.headers.get("x-correlation-id") || requestId;
  headers.set("x-request-id", requestId);
  headers.set("x-correlation-id", correlationId);
  const cookie = request.headers.get("cookie");
  if (cookie) headers.set("cookie", cookie);
  const csrf = request.headers.get("x-csrf-token");
  if (csrf) headers.set("x-csrf-token", csrf);
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  headers.set("accept", request.headers.get("accept") ?? "*/*");
  const response = await fetch(target, {
    method: request.method,
    headers,
    body: request.method === "GET" || request.method === "HEAD" ? undefined : await request.arrayBuffer(),
    redirect: "manual",
    cache: "no-store",
  });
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
