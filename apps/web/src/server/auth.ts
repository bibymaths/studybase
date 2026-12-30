/**
 * Server-side helpers for the login session.
 *
 * The API issues a bearer token at POST /auth/login; the web app keeps it in
 * an httpOnly cookie (never readable by page scripts) and adds it to the
 * requests its server makes to the API.
 */
import { cookies } from 'next/headers';
import type { NextRequest } from 'next/server';

export const TOKEN_COOKIE = 'studybase_token';

export function apiBaseUrl(): string {
  return process.env.API_INTERNAL_URL || 'http://localhost:8000';
}

/** Authorization for an upstream call from a route handler: the caller's header, else the session cookie. */
export function authHeaders(req: NextRequest): Record<string, string> {
  const header = req.headers.get('authorization');
  if (header) return { authorization: header };
  const token = req.cookies.get(TOKEN_COOKIE)?.value;
  return token ? { authorization: `Bearer ${token}` } : {};
}

/** Authorization for an upstream call from a server component: the session cookie. */
export async function serverAuthHeaders(): Promise<Record<string, string>> {
  const token = (await cookies()).get(TOKEN_COOKIE)?.value;
  return token ? { authorization: `Bearer ${token}` } : {};
}

export interface SessionUser {
  username: string;
  role: 'viewer' | 'curator' | 'admin';
  auth_mode: string;
}

const RANK = { viewer: 0, curator: 1, admin: 2 } as const;

export function hasRole(user: SessionUser | null, role: keyof typeof RANK): boolean {
  return !!user && RANK[user.role] >= RANK[role];
}

/** The logged-in user (for server components), or null. */
export async function currentUser(): Promise<SessionUser | null> {
  const res = await fetch(`${apiBaseUrl()}/auth/me`, {
    headers: await serverAuthHeaders(),
    cache: 'no-store',
  }).catch(() => null);
  if (!res || !res.ok) return null;
  return (await res.json()) as SessionUser;
}
