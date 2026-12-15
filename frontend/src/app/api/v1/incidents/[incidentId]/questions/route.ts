import { NextRequest, NextResponse } from "next/server";

import { QUESTION_PROXY_TIMEOUT_MS, apiUrl, proxyUnavailable } from "@/lib/internal-api";
import { proxyFailureCategory, unavailableProxyResponse } from "@/lib/proxy-error";

export const maxDuration = 60;

export async function POST(request: NextRequest, context: { params: Promise<{ incidentId: string }> }) {
  const { incidentId } = await context.params;
  const requestId = request.headers.get("x-request-id") || crypto.randomUUID().replaceAll("-", "");
  let target: string;
  try {
    target = apiUrl(request.url, `/api/v1/incidents/${incidentId}/questions`);
  } catch {
    const unavailable = proxyUnavailable(requestId);
    return NextResponse.json(unavailable.body, { status: unavailable.status, headers: unavailable.headers });
  }
  const headers = new Headers();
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
      signal: AbortSignal.timeout(QUESTION_PROXY_TIMEOUT_MS),
    });
  } catch (error) {
    const unavailable = unavailableProxyResponse(proxyFailureCategory(error));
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
  const cookies = response.headers.getSetCookie?.() ?? [];
  for (const cookieValue of cookies) outbound.append("set-cookie", cookieValue);
  return new NextResponse(response.body, { status: response.status, headers: outbound });
}
