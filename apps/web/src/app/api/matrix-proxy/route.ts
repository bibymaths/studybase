import { NextRequest, NextResponse } from 'next/server';

export async function GET(req: NextRequest) {
  const { searchParams } = req.nextUrl;
  const datasetId = searchParams.get('datasetId');
  if (!datasetId) {
    return NextResponse.json({ error: 'datasetId is required' }, { status: 400 });
  }

  // Forward all query params except 'datasetId' to the backend matrix endpoint.
  const upstream = new URLSearchParams();
  searchParams.forEach((value, key) => {
    if (key !== 'datasetId') upstream.append(key, value);
  });
  const qs = upstream.toString();

  const apiBaseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';
  const url = `${apiBaseUrl}/datasets/${datasetId}/matrix${qs ? `?${qs}` : ''}`;
  const res = await fetch(url, { cache: 'no-store' });

  const text = await res.text();

  return new NextResponse(text, {
    status: res.status,
    headers: {
      'content-type': 'application/json',
    },
  });
}