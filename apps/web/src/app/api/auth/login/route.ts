import { NextRequest, NextResponse } from 'next/server';

import { TOKEN_COOKIE, apiBaseUrl } from '@/server/auth';

/** POST /api/auth/login: log in through the API and keep the token in an httpOnly cookie. */
export async function POST(req: NextRequest) {
  const res = await fetch(`${apiBaseUrl()}/auth/login`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: await req.text(),
    cache: 'no-store',
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    return NextResponse.json({ error: body.detail || 'Login failed' }, { status: res.status });
  }
  const out = NextResponse.json({ user: body.user });
  out.cookies.set(TOKEN_COOKIE, body.access_token, {
    httpOnly: true,
    sameSite: 'lax',
    secure: process.env.NODE_ENV === 'production',
    path: '/',
    maxAge: body.expires_in,
  });
  return out;
}
