import { NextRequest, NextResponse } from 'next/server';

const API_INTERNAL_URL =
  process.env.API_INTERNAL_URL || 'http://localhost:8000';

/**
 * POST /api/jobs
 * Proxies job creation requests from the browser to the backend API.
 * The browser cannot reach http://api:8000 directly; all mutations
 * are routed through this Next.js API route.
 */
export async function POST(req: NextRequest) {
  const body = await req.text();
  const res = await fetch(`${API_INTERNAL_URL}/jobs`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body,
    cache: 'no-store',
  });

  const text = await res.text();
  return new NextResponse(text, {
    status: res.status,
    headers: { 'content-type': 'application/json' },
  });
}
