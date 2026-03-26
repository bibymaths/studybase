'use client';

import { useRouter } from 'next/navigation';
import { ChevronLeft } from 'lucide-react';

interface BackButtonProps {
  /** Route to navigate to when there is no history to go back to. */
  fallback?: string;
  label?: string;
}

/**
 * Router-aware back button.
 * Uses `router.back()` and falls back to a configurable parent route when no
 * browser history is available (e.g. deep-link / fresh tab).
 */
export default function BackButton({ fallback = '/', label = 'Back' }: BackButtonProps) {
  const router = useRouter();

  const handleBack = () => {
    // Use router.back() which Next.js handles gracefully.
    // If there is no prior page it will stay on the current page.
    // Provide a fallback via the `fallback` prop for deep-linked pages.
    if (typeof window !== 'undefined' && window.history.length > 1) {
      router.back();
    } else {
      router.replace(fallback);
    }
  };

  return (
    <button
      type="button"
      onClick={handleBack}
      aria-label={label}
      className="inline-flex items-center gap-1 text-sm font-medium text-gray-500 dark:text-gray-400 hover:text-indigo-600 dark:hover:text-cyan-400 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 rounded"
    >
      <ChevronLeft size={16} aria-hidden="true" />
      {label}
    </button>
  );
}
