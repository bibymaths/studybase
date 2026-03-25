'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

// ─── API response types (mirror apps/api/schemas.py MatrixResponse) ──────────

interface MatrixTimepoint {
  id: number;
  label: string;
}

interface MatrixFeature {
  id: number;
  name: string;
  feature_type: string;
}

interface MatrixSample {
  id: number;
  name: string;
  timepoint_id: number | null;
}

interface MatrixResponse {
  dataset_id: number;
  timepoints: MatrixTimepoint[];
  features: MatrixFeature[];
  samples: MatrixSample[];
  /** Flat 1-D, feature-major: measurements[i * n_samples + j] */
  measurements: (number | null)[];
  pagination: {
    limit: number;
    offset: number;
    total_features: number;
    next_offset: number | null;
  };
}

// ─── Feature row (passed from DatasetDetailClient) ───────────────────────────

interface FeatureRow {
  id: number;
  name: string;
  feature_type: string;
}

// ─── Internal chart types ─────────────────────────────────────────────────────

/** A single X-axis data point for one sub-chart. */
type ChartPoint = Record<string, string | number | null>;

interface SubChartData {
  feature: MatrixFeature;
  points: ChartPoint[];
  /** Maximum number of replicates across all buckets (for rendering faint lines). */
  maxReplicates: number;
}

// ─── Constants ────────────────────────────────────────────────────────────────

const MAX_SELECTION = 9;
const GRID_COLS = 3;
const CHART_COLOR = '#2563EB'; // blue-600

// ─── Helpers ──────────────────────────────────────────────────────────────────

function mean(values: number[]): number {
  if (values.length === 0) return 0;
  return values.reduce((a, b) => a + b, 0) / values.length;
}

function formatTick(v: unknown): string {
  if (typeof v !== 'number') return String(v);
  if (Math.abs(v) >= 10_000) return `${(v / 1_000).toFixed(0)}k`;
  if (Math.abs(v) >= 1) return v.toFixed(1);
  return v.toFixed(2);
}

// ─── Component ────────────────────────────────────────────────────────────────

interface TrajectoryGridProps {
  datasetId: string;
  features: FeatureRow[];
}

export default function TrajectoryGrid({
  datasetId,
  features,
}: TrajectoryGridProps) {
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [matrixData, setMatrixData] = useState<MatrixResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // ── Feature selection ────────────────────────────────────────────────────────

  const toggleFeature = useCallback((id: number) => {
    setSelectedIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= MAX_SELECTION) return prev;
      return [...prev, id];
    });
  }, []);

  const clearSelection = useCallback(() => setSelectedIds([]), []);

  // ── Fetch matrix data for selected features ───────────────────────────────────

  useEffect(() => {
    if (selectedIds.length === 0) {
      setMatrixData(null);
      setLoading(false);
      setError(null);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    const params = new URLSearchParams({
      datasetId,
      limit: String(selectedIds.length),
      offset: '0',
    });
    selectedIds.forEach((id) => params.append('feature_ids', String(id)));

    fetch(`/api/matrix-proxy?${params.toString()}`, {
      signal: controller.signal,
    })
      .then(async (res) => {
        if (!res.ok) {
          const body = (await res
            .json()
            .catch(() => ({}))) as Record<string, unknown>;
          throw new Error(
            String(body.detail ?? body.error ?? 'Failed to load matrix data'),
          );
        }
        return res.json() as Promise<MatrixResponse>;
      })
      .then((data) => {
        setMatrixData(data);
      })
      .catch((err) => {
        if (err instanceof Error && err.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Unknown error');
      })
      .finally(() => {
        setLoading(false);
      });

    return () => {
      controller.abort();
    };
  }, [selectedIds, datasetId]);

  // ── Derive per-feature sub-chart data ─────────────────────────────────────────

  const subCharts = useMemo<SubChartData[]>(() => {
    if (!matrixData || matrixData.features.length === 0) return [];

    const { features: mFeatures, samples, timepoints, measurements } =
      matrixData;
    const nSamples = samples.length;

    const hasTimepoints =
      timepoints.length > 0 && samples.some((s) => s.timepoint_id !== null);

    // Build X buckets: group by timepoint, or treat each sample as its own bucket.
    type Bucket = { label: string; sampleIndices: number[] };
    let buckets: Bucket[];

    if (hasTimepoints) {
      const byTimepointId = new Map<number, number[]>();
      samples.forEach((s, si) => {
        if (s.timepoint_id !== null) {
          const arr = byTimepointId.get(s.timepoint_id) ?? [];
          arr.push(si);
          byTimepointId.set(s.timepoint_id, arr);
        }
      });
      buckets = timepoints.map((tp) => ({
        label: tp.label,
        sampleIndices: byTimepointId.get(tp.id) ?? [],
      }));
    } else {
      buckets = samples.map((s, si) => ({
        label: s.name,
        sampleIndices: [si],
      }));
    }

    // Maximum replicates across all buckets (determines how many faint lines to draw).
    const maxReplicates = buckets.reduce(
      (m, b) => Math.max(m, b.sampleIndices.length),
      0,
    );

    return mFeatures.map((feature, fi) => {
      const values = measurements.slice(fi * nSamples, (fi + 1) * nSamples);

      const points: ChartPoint[] = buckets.map(({ label, sampleIndices }) => {
        const pt: ChartPoint = { label };
        const numericVals: number[] = [];

        // One slot per replicate position
        sampleIndices.forEach((si, ri) => {
          const v = values[si];
          pt[`r${ri}`] = v ?? null;
          if (v !== null && v !== undefined) numericVals.push(v);
        });

        // Fill unused replicate slots with null so Recharts lines stay consistent
        for (let ri = sampleIndices.length; ri < maxReplicates; ri++) {
          pt[`r${ri}`] = null;
        }

        pt.mean = numericVals.length > 0 ? mean(numericVals) : null;
        return pt;
      });

      return { feature, points, maxReplicates };
    });
  }, [matrixData]);

  // ── Global Y-axis domain (synchronized across all sub-charts) ────────────────

  const [globalMin, globalMax] = useMemo<[number, number]>(() => {
    let min = Infinity;
    let max = -Infinity;

    subCharts.forEach(({ points }) => {
      points.forEach((pt) => {
        Object.entries(pt).forEach(([k, v]) => {
          if (
            (k === 'mean' || k.startsWith('r')) &&
            typeof v === 'number' &&
            isFinite(v)
          ) {
            if (v < min) min = v;
            if (v > max) max = v;
          }
        });
      });
    });

    if (!isFinite(min) || !isFinite(max)) return [0, 1];

    // Add 5% padding so data points don't sit on the axis edges
    const padding = (max - min) * 0.05 || 0.1;
    return [min - padding, max + padding];
  }, [subCharts]);

  // ── Derived helpers ───────────────────────────────────────────────────────────

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);
  const canSelectMore = selectedIds.length < MAX_SELECTION;
  const yDomain: [number, number] = [globalMin, globalMax];

  /** True when the fetched dataset has a time axis (timepoints linked to samples). */
  const hasTimepoints = useMemo(
    () =>
      matrixData !== null &&
      matrixData.timepoints.length > 0 &&
      matrixData.samples.some((s) => s.timepoint_id !== null),
    [matrixData],
  );

  // ── Render ────────────────────────────────────────────────────────────────────

  return (
    <div className="space-y-4">
      {/* ── Feature selection ─────────────────────────────────────────────────── */}
      <div>
        <p className="mb-2 text-sm text-gray-600">
          Select up to {MAX_SELECTION} features to compare trajectories
          simultaneously.
          {selectedIds.length > 0 && (
            <span className="ml-2 font-medium text-blue-600">
              {selectedIds.length}&thinsp;/&thinsp;{MAX_SELECTION} selected
            </span>
          )}
        </p>

        <div className="flex max-h-48 flex-wrap gap-2 overflow-y-auto rounded-md border border-gray-200 bg-gray-50 p-3">
          {features.map((f) => {
            const isSelected = selectedSet.has(f.id);
            const isDisabled = !isSelected && !canSelectMore;
            return (
              <button
                key={f.id}
                onClick={() => toggleFeature(f.id)}
                disabled={isDisabled}
                aria-pressed={isSelected}
                title={`${f.feature_type}: ${f.name}`}
                className={`rounded-full border px-2.5 py-1 text-xs font-medium transition-all duration-150 ${
                  isSelected
                    ? 'border-blue-500 bg-blue-100 text-blue-700'
                    : isDisabled
                      ? 'cursor-not-allowed border-gray-200 bg-white text-gray-300'
                      : 'border-gray-300 bg-white text-gray-700 hover:border-blue-400 hover:bg-blue-50'
                }`}
              >
                {f.name}
              </button>
            );
          })}
        </div>

        {selectedIds.length > 0 && (
          <button
            onClick={clearSelection}
            className="mt-2 text-xs text-gray-500 underline hover:text-gray-700"
          >
            Clear selection
          </button>
        )}
      </div>

      {/* ── Loading state ─────────────────────────────────────────────────────── */}
      {loading && (
        <div className="flex h-24 items-center justify-center text-sm text-gray-500">
          Loading trajectory data…
        </div>
      )}

      {/* ── Error state ───────────────────────────────────────────────────────── */}
      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* ── Trellis / small-multiples grid ────────────────────────────────────── */}
      {!loading && subCharts.length > 0 && (
        <>
          <p className="text-xs text-gray-500">
            Y-axis domain [{formatTick(globalMin)}, {formatTick(globalMax)}]
            synchronized across all panels.
            {subCharts[0]?.maxReplicates > 1 &&
              ' Faint lines = individual replicates; bold line = mean.'}
          </p>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: `repeat(${GRID_COLS}, 1fr)`,
              gap: '12px',
            }}
          >
            {subCharts.map(({ feature, points, maxReplicates }) => (
              <div
                key={feature.id}
                className="rounded-lg border border-gray-200 bg-white p-3 shadow-sm"
              >
                <h4
                  className="mb-1 truncate text-xs font-semibold text-gray-700"
                  title={`${feature.feature_type}: ${feature.name}`}
                >
                  {feature.name}
                </h4>

                <ResponsiveContainer width="100%" height={180}>
                  <LineChart
                    data={points}
                    margin={{ top: 4, right: 8, left: 0, bottom: 20 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#F3F4F6" />

                    <XAxis
                      dataKey="label"
                      tick={{ fontSize: 9, fill: '#9CA3AF' }}
                      tickLine={false}
                      axisLine={{ stroke: '#E5E7EB' }}
                      label={{
                        value: hasTimepoints ? 'Timepoint' : 'Sample',
                        position: 'insideBottom',
                        offset: -10,
                        fontSize: 9,
                        fill: '#9CA3AF',
                      }}
                    />

                    <YAxis
                      domain={yDomain}
                      tick={{ fontSize: 9, fill: '#9CA3AF' }}
                      tickLine={false}
                      axisLine={{ stroke: '#E5E7EB' }}
                      tickFormatter={formatTick}
                      width={36}
                    />

                    <Tooltip
                      contentStyle={{
                        fontSize: 11,
                        borderRadius: '6px',
                        padding: '4px 8px',
                      }}
                      formatter={(v: unknown, name: string) => [
                        typeof v === 'number' ? v.toFixed(4) : '–',
                        name,
                      ]}
                    />

                    {/* Faint replicate lines (one per biological replicate) */}
                    {maxReplicates > 1 &&
                      Array.from({ length: maxReplicates }).map((_, ri) => (
                        <Line
                          key={`r${ri}`}
                          type="monotone"
                          dataKey={`r${ri}`}
                          stroke={CHART_COLOR}
                          strokeWidth={1}
                          strokeOpacity={0.3}
                          dot={false}
                          legendType="none"
                          isAnimationActive={false}
                          connectNulls={false}
                        />
                      ))}

                    {/* Bold mean line */}
                    <Line
                      type="monotone"
                      dataKey="mean"
                      name="Mean"
                      stroke={CHART_COLOR}
                      strokeWidth={2.5}
                      strokeOpacity={1}
                      dot={{ r: 3, fill: CHART_COLOR, strokeWidth: 0 }}
                      activeDot={{
                        r: 5,
                        fill: CHART_COLOR,
                        strokeWidth: 1.5,
                        stroke: '#fff',
                      }}
                      isAnimationActive={false}
                      connectNulls={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ))}
          </div>
        </>
      )}

      {/* ── Empty state ───────────────────────────────────────────────────────── */}
      {!loading && !error && selectedIds.length === 0 && (
        <div className="flex h-48 items-center justify-center rounded-lg border border-dashed border-gray-300 text-sm text-gray-400">
          Select features above to visualize their temporal trajectories
        </div>
      )}
    </div>
  );
}
