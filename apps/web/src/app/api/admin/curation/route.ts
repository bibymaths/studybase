import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

/**
 * Proxy: GET /api/admin/curation → API_INTERNAL_URL/admin/curation
 *
 * Used by the client-side React Query hook in CurationDashboard to refresh
 * the study list without a full page reload.
 */
export async function GET() {
  const apiBaseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';
  const res = await fetch(`${apiBaseUrl}/admin/curation`, { cache: 'no-store' });
  const text = await res.text();
  return new NextResponse(text, {
    status: res.status,
    headers: { 'content-type': 'application/json' },
  });
}
