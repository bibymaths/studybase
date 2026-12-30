import { NextRequest, NextResponse } from 'next/server';

const API_INTERNAL_URL =
  process.env.API_INTERNAL_URL || 'http://localhost:8000';

/**
 * GET /api/files/[id]
 * Proxies a dataset file download (GET /files/{id} on the API) for the browser.
 */
export async function GET(
  _req: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  const { id } = await params;
  const res = await fetch(`${API_INTERNAL_URL}/files/${id}`, {
    cache: 'no-store',
  });

  // Stream the response body (may be binary / text)
  const body = await res.arrayBuffer();
  const contentType =
    res.headers.get('content-type') || 'application/octet-stream';
  const contentDisposition = res.headers.get('content-disposition');

  const headers: HeadersInit = { 'content-type': contentType };
  if (contentDisposition) {
    headers['content-disposition'] = contentDisposition;
  }

  return new NextResponse(body, { status: res.status, headers });
}
