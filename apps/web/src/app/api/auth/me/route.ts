import { NextRequest, NextResponse } from 'next/server';

import { apiBaseUrl, authHeaders } from '@/server/auth';

export const dynamic = 'force-dynamic';

/** GET /api/auth/me: the logged-in user, or 401. */
export async function GET(req: NextRequest) {
  const res = await fetch(`${apiBaseUrl()}/auth/me`, {
    headers: authHeaders(req),
    cache: 'no-store',
  });
  return new NextResponse(await res.text(), {
    status: res.status,
    headers: { 'content-type': 'application/json' },
  });
}
