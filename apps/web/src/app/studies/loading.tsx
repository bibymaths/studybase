import RouteTransitionLoader from '@/components/ui/RouteTransitionLoader';

/**
 * Next.js loading segment for /studies.
 * Shown automatically by the App Router while the page is fetching data.
 */
export default function StudiesLoading() {
  return <RouteTransitionLoader />;
}
