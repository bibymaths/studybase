import { ReactNode } from 'react';
import BackButton from '@/components/ui/BackButton';

/**
 * Shared layout for every route under /studies (including /studies/[id]).
 * Renders a consistent back-button above the page content.
 */
export default function StudiesLayout({ children }: { children: ReactNode }) {
  return (
    <div>
      <div className="px-6 pt-4">
        <BackButton fallback="/" label="Back" />
      </div>
      {children}
    </div>
  );
}
