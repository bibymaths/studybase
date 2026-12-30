import { NextRequest, NextResponse } from 'next/server';

import { authHeaders } from '@/server/auth';

/**
 * Proxy: POST /api/admin/datasets/[id]/new-version → API_INTERNAL_URL/datasets/{id}/new-version
 *
 * Triggers the archive-and-version flow for a dataset: archives the current
 * version and creates a fresh successor with incremented version number.  The
 * caller's Authorization and Cookie headers are forwarded so the backend can
 * enforce its admin key check.
 */
export async function POST(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) {
    return NextResponse.json({ error: 'Invalid dataset id' }, { status: 400 });
  }

  const apiBaseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';

  // The caller's Authorization header, else the login session's token.
  const upstreamHeaders: Record<string, string> = { ...authHeaders(req) };

  const res = await fetch(
    `${apiBaseUrl}/datasets/${encodeURIComponent(id)}/new-version`,
    { method: 'POST', headers: upstreamHeaders },
  );
  const text = await res.text();
  return new NextResponse(text, {
    status: res.status,
    headers: { 'content-type': 'application/json' },
  });
}
