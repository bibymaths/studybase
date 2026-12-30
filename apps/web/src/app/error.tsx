'use client';

import Link from 'next/link';
import { useEffect } from 'react';
import ErrorDinoGame from '@/components/ui/ErrorDinoGame';

interface ErrorPageProps {
  error: Error & { digest?: string };
  reset: () => void;
}

/**
 * Global Next.js App Router error boundary.
 *
 * Preserves the natural error message and structure, and additionally offers
 * the playable dino mini-game so users have something to do while the
 * error is being investigated.
 */
export default function GlobalError({ error, reset }: ErrorPageProps) {
  useEffect(() => {
    // Log to error reporting service if available
    if (process.env.NODE_ENV !== 'development') {
      console.error('[App Error Boundary]', error);
    }
  }, [error]);

  return (
    <div className="min-h-screen flex flex-col items-center justify-center px-6 py-20 bg-white dark:bg-gray-950">
      <div className="max-w-xl w-full text-center">
        {/* ── Error content (preserved) ───────────────────────────────── */}
        <div className="mb-6">
          <span className="text-5xl">⚠️</span>
          <h1 className="mt-4 text-2xl font-bold text-gray-900 dark:text-white">
            Something went wrong
          </h1>
          <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
            {error.message || 'An unexpected error occurred.'}
          </p>
          {error.digest && (
            <p className="mt-1 text-xs text-gray-400 dark:text-gray-600 font-mono">
              Error ID: {error.digest}
            </p>
          )}
        </div>

        {/* ── Actions ─────────────────────────────────────────────────── */}
        <div className="flex flex-wrap justify-center gap-3 mb-8">
          <button
            onClick={reset}
            className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow hover:bg-indigo-700 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
          >
            Try again
          </button>
          <Link
            href="/"
            className="rounded-lg border border-gray-300 dark:border-gray-600 px-5 py-2.5 text-sm font-semibold text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
          >
            Go home
          </Link>
        </div>

        {/* ── Optional dino mini-game ──────────────────────────────────── */}
        <div className="rounded-xl border border-gray-200 dark:border-gray-700 p-4 bg-gray-50 dark:bg-gray-900">
          <p className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-3">
            Play while this is fixed 🦕
          </p>
          <ErrorDinoGame />
        </div>
      </div>
    </div>
  );
}
