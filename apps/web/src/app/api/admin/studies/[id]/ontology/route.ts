import { NextRequest, NextResponse } from 'next/server';

import { authHeaders } from '@/server/auth';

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
  { params }: { params: Promise<{ id: string }> },
) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) {
    return NextResponse.json({ error: 'Invalid study id' }, { status: 400 });
  }

  const apiBaseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';
  const body = await req.text();

  const upstreamHeaders = new Headers();
  upstreamHeaders.set('content-type', 'application/json');
  // The caller's Authorization header, else the login session's token.
  for (const [k, v] of Object.entries(authHeaders(req))) upstreamHeaders.set(k, v);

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
