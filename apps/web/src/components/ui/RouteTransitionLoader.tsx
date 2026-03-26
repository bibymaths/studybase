/**
 * RouteTransitionLoader
 *
 * Ripple-cell animation loader shown as a full-page overlay during route
 * transitions (used in Next.js loading.tsx segments).
 *
 * The loader uses CSS custom properties and keyframe animations defined in
 * globals.css under the `.rpl-*` namespace so they don't collide with other
 * app styles.
 */
export default function RouteTransitionLoader() {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-white/80 dark:bg-gray-950/80 backdrop-blur-sm"
      role="status"
      aria-label="Loading page…"
      aria-live="polite"
    >
      {/* Ripple grid – 3×3 cells */}
      <div className="rpl-loader">
        <div className="rpl-cell rpl-d-1" />
        <div className="rpl-cell rpl-d-2" />
        <div className="rpl-cell rpl-d-3" />
        <div className="rpl-cell rpl-d-4" />
        <div className="rpl-cell rpl-d-1" />
        <div className="rpl-cell rpl-d-2" />
        <div className="rpl-cell rpl-d-3" />
        <div className="rpl-cell rpl-d-4" />
        <div className="rpl-cell" />
      </div>
      <span className="sr-only">Loading…</span>
    </div>
  );
}
