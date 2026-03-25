import { NextRequest, NextResponse } from 'next/server';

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
  { params }: { params: { id: string } },
) {
  const { id } = params;
  if (!/^\d+$/.test(id)) {
    return NextResponse.json({ error: 'Invalid dataset id' }, { status: 400 });
  }

  const apiBaseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';

  const upstreamHeaders: HeadersInit = {};
  const authorization = req.headers.get('authorization');
  if (authorization) upstreamHeaders['authorization'] = authorization;
  const cookie = req.headers.get('cookie');
  if (cookie) upstreamHeaders['cookie'] = cookie;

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
