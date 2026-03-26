import { NextRequest, NextResponse } from 'next/server';

const API_INTERNAL_URL =
  process.env.API_INTERNAL_URL || 'http://localhost:8000';

/**
 * GET /api/features/trajectory
 * Proxies feature trajectory requests from the browser to the backend API.
 * Forwards all query parameters (feature_name, measurement_type).
 */
export async function GET(req: NextRequest) {
  const search = req.nextUrl.searchParams.toString();
  const url = `${API_INTERNAL_URL}/features/trajectory${search ? `?${search}` : ''}`;
  try {
    const res = await fetch(url, { cache: 'no-store' });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Unknown error';
    return NextResponse.json(
      { detail: `Failed to fetch trajectory data: ${message}` },
      { status: 502 },
    );
  }
}
