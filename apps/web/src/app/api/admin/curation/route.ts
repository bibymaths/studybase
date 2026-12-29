import { NextRequest, NextResponse } from 'next/server';

import { authHeaders } from '@/server/auth';

export const dynamic = 'force-dynamic';

/**
 * Proxy: GET /api/admin/curation → API_INTERNAL_URL/admin/curation
 *
 * Used by the client-side React Query hook in CurationDashboard to refresh
 * the study list without a full page reload.  The caller's Authorization and
 * the login session's token are forwarded so the API can check the role.
 */
export async function GET(req: NextRequest) {
  const apiBaseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';

  // The caller's Authorization header, else the login session's token.
  const upstreamHeaders: Record<string, string> = { ...authHeaders(req) };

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
