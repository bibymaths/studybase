import { NextRequest, NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

/**
 * Proxy: GET /api/admin/curation → API_INTERNAL_URL/admin/curation
 *
 * Used by the client-side React Query hook in CurationDashboard to refresh
 * the study list without a full page reload.  The caller's Authorization and
 * Cookie headers are forwarded so the backend can enforce its admin key check.
 */
export async function GET(req: NextRequest) {
  const apiBaseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';

  const upstreamHeaders: HeadersInit = {};
  const authorization = req.headers.get('authorization');
  if (authorization) upstreamHeaders['authorization'] = authorization;
  const cookie = req.headers.get('cookie');
  if (cookie) upstreamHeaders['cookie'] = cookie;

  const res = await fetch(`${apiBaseUrl}/admin/curation`, {
    cache: 'no-store',
    headers: upstreamHeaders,
  });
  const text = await res.text();
  return new NextResponse(text, {
    status: res.status,
    headers: { 'content-type': 'application/json' },
  });
}
