import { NextRequest, NextResponse } from 'next/server';

/**
 * Proxy: PATCH /api/admin/studies/[id]/ontology → API_INTERNAL_URL/admin/studies/{id}/ontology
 *
 * Forwards the request body (JSON) directly to the backend and returns the
 * updated ontology record with its recomputed completeness score.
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
  const res = await fetch(
    `${apiBaseUrl}/admin/studies/${encodeURIComponent(id)}/ontology`,
    {
      method: 'PATCH',
      headers: { 'content-type': 'application/json' },
      body,
    },
  );
  const text = await res.text();
  return new NextResponse(text, {
    status: res.status,
    headers: { 'content-type': 'application/json' },
  });
}
