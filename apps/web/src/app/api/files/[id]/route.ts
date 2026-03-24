import { NextRequest, NextResponse } from 'next/server';

const API_INTERNAL_URL =
  process.env.API_INTERNAL_URL || 'http://localhost:8000';

/**
 * GET /api/files/[id]
 * Proxies job result file downloads from the browser to the backend API.
 * JobStatus builds a download link using ${apiBaseUrl}/files/${job.result_file_id}.
 * With apiBaseUrl="/api", that becomes /api/files/:id which is handled here.
 */
export async function GET(
  _req: NextRequest,
  { params }: { params: { id: string } },
) {
  const res = await fetch(`${API_INTERNAL_URL}/files/${params.id}`, {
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
