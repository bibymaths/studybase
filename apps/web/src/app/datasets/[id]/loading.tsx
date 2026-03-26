import RouteTransitionLoader from '@/components/ui/RouteTransitionLoader';

/**
 * Next.js loading segment for /datasets/[id].
 * Shown automatically by the App Router while the dataset detail page fetches data.
 */
export default function DatasetDetailLoading() {
  return <RouteTransitionLoader />;
}
