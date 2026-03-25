import { NextRequest, NextResponse } from 'next/server';

/**
 * Proxy: POST /api/admin/datasets/[id]/new-version → API_INTERNAL_URL/datasets/{id}/new-version
 *
 * Triggers the archive-and-version flow for a dataset: archives the current
 * version and creates a fresh successor with incremented version number.
 */
export async function POST(
  _req: NextRequest,
  { params }: { params: { id: string } },
) {
  const { id } = params;
  if (!/^\d+$/.test(id)) {
    return NextResponse.json({ error: 'Invalid dataset id' }, { status: 400 });
  }

  const apiBaseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';
  const res = await fetch(
    `${apiBaseUrl}/datasets/${encodeURIComponent(id)}/new-version`,
    { method: 'POST' },
  );
  const text = await res.text();
  return new NextResponse(text, {
    status: res.status,
    headers: { 'content-type': 'application/json' },
  });
}
