'use client';

import HeatmapCanvas from './HeatmapCanvas';

/**
 * Matrix tab content – delegates to the Canvas-based heatmap renderer so that
 * large matrices (up to 10 000 features × 100 samples) are drawn without
 * creating DOM nodes per cell.
 */
export default function MatrixClient({ datasetId }: { datasetId: string }) {
  return <HeatmapCanvas datasetId={datasetId} />;
}