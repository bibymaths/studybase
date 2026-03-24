import { NextRequest, NextResponse } from 'next/server';

export async function GET(req: NextRequest) {
  const datasetId = req.nextUrl.searchParams.get('datasetId');
  if (!datasetId) {
    return NextResponse.json({ error: 'datasetId is required' }, { status: 400 });
  }

  const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://api:8000';
  const res = await fetch(`${apiBaseUrl}/datasets/${datasetId}/matrix`, {
    cache: 'no-store',
  });

  const text = await res.text();

  return new NextResponse(text, {
    status: res.status,
    headers: {
      'content-type': 'application/json',
    },
  });
}