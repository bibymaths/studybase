import { NextRequest, NextResponse } from 'next/server';

/**
 * Proxy: PATCH /api/admin/studies/[id]/ontology → API_INTERNAL_URL/admin/studies/{id}/ontology
 *
 * Forwards the request body (JSON) directly to the backend and returns the
 * updated ontology record with its recomputed completeness score.  The
 * caller's Authorization and Cookie headers are forwarded so the backend can
 * enforce its admin key check.
 */
export async function PATCH(
  req: NextRequest,
  { params }: { params: { id: string } },
) {
  const { id } = params;
  if (!/^\d+$/.test(id)) {
    return NextResponse.json({ error: 'Invalid study id' }, { status: 400 });
  }

  const apiBaseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';
  const body = await req.text();

  const upstreamHeaders = new Headers();
  upstreamHeaders.set('content-type', 'application/json');
  const authorization = req.headers.get('authorization');
  if (authorization) upstreamHeaders.set('authorization', authorization);
  const cookie = req.headers.get('cookie');
  if (cookie) upstreamHeaders.set('cookie', cookie);

  const res = await fetch(
    `${apiBaseUrl}/admin/studies/${encodeURIComponent(id)}/ontology`,
    {
      method: 'PATCH',
      headers: upstreamHeaders,
      body,
    },
  );
  const text = await res.text();
  return new NextResponse(text, {
    status: res.status,
    headers: { 'content-type': 'application/json' },
  });
}
