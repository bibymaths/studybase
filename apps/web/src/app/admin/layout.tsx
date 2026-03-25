'use client';

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState } from 'react';

/**
 * Admin area layout.
 *
 * Wraps all /admin/* pages with a React Query ``QueryClientProvider`` so that
 * child client components can use ``useQuery`` and ``useMutation`` hooks for
 * data fetching and optimistic updates without having to instantiate their own
 * query clients.
 */
export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 30_000, retry: 1 },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}
