import RouteTransitionLoader from '@/components/ui/RouteTransitionLoader';

/**
 * Next.js loading segment for /studies/[id].
 * Shown automatically by the App Router while the study detail page fetches data.
 */
export default function StudyDetailLoading() {
  return <RouteTransitionLoader />;
}
