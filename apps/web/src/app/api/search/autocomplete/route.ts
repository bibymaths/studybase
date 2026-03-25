import { NextRequest, NextResponse } from 'next/server';

const API_INTERNAL_URL =
  process.env.API_INTERNAL_URL || 'http://localhost:8000';

/**
 * GET /api/search/autocomplete
 * Proxies autocomplete requests from the browser to the backend API.
 * Forwards the `q` query parameter to the backend /search/autocomplete endpoint.
 */
export async function GET(req: NextRequest) {
  const search = req.nextUrl.searchParams.toString();
  const url = `${API_INTERNAL_URL}/search/autocomplete${search ? `?${search}` : ''}`;
  const res = await fetch(url, { cache: 'no-store' });
  const data = await res.json();
  return NextResponse.json(data, { status: res.status });
}
