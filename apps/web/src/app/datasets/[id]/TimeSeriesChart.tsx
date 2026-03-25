'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CartesianGrid,
  ErrorBar,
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

interface MatrixPagination {
  limit: number;
  offset: number;
  total_features: number;
  next_offset: number | null;
}

interface MatrixResponse {
  dataset_id: number;
  timepoints: MatrixTimepoint[];
  features: MatrixFeature[];
  samples: MatrixSample[];
  /** Flat 1-D, feature-major: measurements[i * n_samples + j] */
  measurements: (number | null)[];
  pagination: MatrixPagination;
}

// ─── Internal chart types ─────────────────────────────────────────────────────

interface FeatureRow {
  feature: MatrixFeature;
  /** Expression values indexed by sample position (same order as samples[]). */
  values: (number | null)[];
}

type ChartDataPoint = Record<string, string | number | null>;

// ─── Constants ────────────────────────────────────────────────────────────────

const PAGE_SIZE = 20;

/** 12 high-contrast colours that remain legible on a white background. */
const FEATURE_COLORS = [
  '#2563EB', // blue-600
  '#DC2626', // red-600
  '#16A34A', // green-600
  '#D97706', // amber-600
  '#7C3AED', // violet-600
  '#0891B2', // cyan-600
  '#DB2777', // pink-600
  '#65A30D', // lime-600
  '#EA580C', // orange-600
  '#0F766E', // teal-700
  '#4338CA', // indigo-700
  '#B45309', // amber-700
];

// ─── Helpers ──────────────────────────────────────────────────────────────────

function mean(values: number[]): number {
  return values.reduce((a, b) => a + b, 0) / values.length;
}

function populationStdDev(values: number[], avg: number): number {
  const variance =
    values.reduce((acc, v) => acc + (v - avg) ** 2, 0) / values.length;
  return Math.sqrt(variance);
}

function formatTick(v: unknown): string {
  if (typeof v !== 'number') return String(v);
  if (v >= 10_000) return `${(v / 1000).toFixed(0)}k`;
  if (v >= 1) return v.toFixed(1);
  return v.toFixed(3);
}

// ─── Component ────────────────────────────────────────────────────────────────

interface TimeSeriesChartProps {
  datasetId: string;
}

export default function TimeSeriesChart({ datasetId }: TimeSeriesChartProps) {
  const [timepoints, setTimepoints] = useState<MatrixTimepoint[]>([]);
  const [samples, setSamples] = useState<MatrixSample[]>([]);
  const [featureRows, setFeatureRows] = useState<FeatureRow[]>([]);
  const [pagination, setPagination] = useState<MatrixPagination | null>(null);
  const [visibleIds, setVisibleIds] = useState<Set<number>>(new Set());
  const [scaleType, setScaleType] = useState<'linear' | 'log'>('linear');
  const [loading, setLoading] = useState(false);
  const [initialized, setInitialized] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // ── Data loading ────────────────────────────────────────────────────────────

  const loadPage = useCallback(
    async (offset: number) => {
      setLoading(true);
      setError(null);
      try {
        const url = `/api/matrix-proxy?datasetId=${encodeURIComponent(datasetId)}&limit=${PAGE_SIZE}&offset=${offset}`;
        const res = await fetch(url);
        if (!res.ok) {
          const body = await res.json().catch(() => ({})) as Record<string, unknown>;
          throw new Error(
            String(body.detail ?? body.error ?? 'Failed to load matrix data'),
          );
        }
        const data: MatrixResponse = await res.json();
        const nSamples = data.samples.length;

        const newRows: FeatureRow[] = data.features.map((feature, fi) => ({
          feature,
          values: data.measurements.slice(
            fi * nSamples,
            (fi + 1) * nSamples,
          ),
        }));

        if (offset === 0) {
          setTimepoints(data.timepoints);
          setSamples(data.samples);
          setFeatureRows(newRows);
          setVisibleIds(new Set(data.features.map((f) => f.id)));
          setInitialized(true);
        } else {
          setFeatureRows((prev) => [...prev, ...newRows]);
          setVisibleIds((prev) => {
            const next = new Set(prev);
            data.features.forEach((f) => next.add(f.id));
            return next;
          });
        }

        setPagination(data.pagination);
      } catch (err) {
        const msg =
          err instanceof Error ? err.message : 'Unknown error loading chart data';
        setError(msg);
      } finally {
        setLoading(false);
      }
    },
    [datasetId],
  );

  useEffect(() => {
    // When datasetId changes (via loadPage dependency), reset dataset-specific
    // state before loading the first page to avoid rendering stale data.
    setInitialized(false);
    setTimepoints([]);
    setSamples([]);
    setFeatureRows([]);
    setPagination(null);
    setVisibleIds(new Set());
    setError(null);
    loadPage(0);
  }, [loadPage]);

  // ── Chart data derivation ───────────────────────────────────────────────────

  /** True when samples are linked to timepoints (i.e. dataset has a time axis). */
  const hasTimepoints = useMemo(
    () => timepoints.length > 0 && samples.some((s) => s.timepoint_id !== null),
    [timepoints, samples],
  );

  /**
   * Build the recharts data array.
   * Each entry represents one x-axis tick (timepoint or sample).
   * For each feature i the entry contains:
   *   `f{id}_mean`  – mean expression across samples at this timepoint
   *   `f{id}_err`   – population std-dev (null when only one sample exists)
   */
  const chartData = useMemo<ChartDataPoint[]>(() => {
    if (!initialized || featureRows.length === 0) return [];

    type XBucket = { label: string; sampleIndices: number[] };

    let buckets: XBucket[];

    if (hasTimepoints) {
      // Pre-index samples by timepoint_id in a single O(n_samples) pass so
      // bucket construction is O(n_timepoints) rather than O(n_timepoints × n_samples).
      const samplesByTimepointId = new Map<number, number[]>();
      samples.forEach((s, si) => {
        if (s.timepoint_id !== null) {
          const arr = samplesByTimepointId.get(s.timepoint_id) ?? [];
          arr.push(si);
          samplesByTimepointId.set(s.timepoint_id, arr);
        }
      });
      buckets = timepoints.map((tp) => ({
        label: tp.label,
        sampleIndices: samplesByTimepointId.get(tp.id) ?? [],
      }));
    } else {
      buckets = samples.map((s, si) => ({ label: s.name, sampleIndices: [si] }));
    }

    return buckets.map(({ label, sampleIndices }) => {
      const point: ChartDataPoint = { label };

      featureRows.forEach(({ feature, values }) => {
        const tpVals = sampleIndices
          .map((si) => values[si])
          .filter((v): v is number => v !== null);

        if (tpVals.length === 0) {
          point[`f${feature.id}_mean`] = null;
          point[`f${feature.id}_err`] = null;
        } else {
          const avg = mean(tpVals);
          // When log scale is active, clamp non-positive means to null so
          // Recharts doesn't attempt to render invalid log(x≤0) values.
          const logInvalid = scaleType === 'log' && avg <= 0;
          point[`f${feature.id}_mean`] = logInvalid ? null : avg;
          point[`f${feature.id}_err`] =
            !logInvalid && tpVals.length > 1
              ? populationStdDev(tpVals, avg)
              : null;
        }
      });

      return point;
    });
  }, [initialized, featureRows, timepoints, samples, scaleType]);

  /** True when at least one data-point has a non-null std-dev for any feature. */
  const hasErrorBars = useMemo(
    () =>
      chartData.some((pt) =>
        featureRows.some(({ feature }) => pt[`f${feature.id}_err`] !== null),
      ),
    [chartData, featureRows],
  );

  // ── Feature toggle ──────────────────────────────────────────────────────────

  const toggleFeature = useCallback((featureId: number) => {
    setVisibleIds((prev) => {
      const next = new Set(prev);
      if (next.has(featureId)) next.delete(featureId);
      else next.add(featureId);
      return next;
    });
  }, []);

  // ── Render ──────────────────────────────────────────────────────────────────

  if (error) {
    return (
      <div className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {error}
      </div>
    );
  }

  if (!initialized && loading) {
    return (
      <div className="flex h-64 items-center justify-center text-sm text-gray-500">
        Loading chart data…
      </div>
    );
  }

  if (initialized && featureRows.length === 0) {
    return (
      <div className="p-4 text-sm text-gray-500">
        No features found for this dataset.
      </div>
    );
  }

  const yDomain: [number | string, number | string] =
    scaleType === 'log' ? [0.001, 'auto'] : ['auto', 'auto'];

  return (
    <div className="space-y-4">
      {/* ── Controls bar ─────────────────────────────────────────────────────── */}
      <div className="flex flex-wrap items-center gap-3">
        {/* Scale toggle */}
        <div
          className="flex overflow-hidden rounded-md border border-gray-300"
          role="group"
          aria-label="Y-axis scale"
        >
          {(['linear', 'log'] as const).map((type) => (
            <button
              key={type}
              onClick={() => setScaleType(type)}
              className={`px-3 py-1.5 text-sm font-medium capitalize transition-colors ${
                scaleType === type
                  ? 'bg-emerald-600 text-white'
                  : 'bg-white text-gray-700 hover:bg-gray-50'
              }`}
            >
              {type}
            </button>
          ))}
        </div>

        {/* Pagination status */}
        {pagination && (
          <span className="text-sm text-gray-500">
            {featureRows.length}&thinsp;/&thinsp;{pagination.total_features}{' '}
            features loaded
          </span>
        )}

        {/* Load-more button */}
        {pagination?.next_offset != null && (
          <button
            onClick={() => loadPage(pagination.next_offset!)}
            disabled={loading}
            className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? 'Loading…' : 'Load More Features'}
          </button>
        )}
      </div>

      {/* ── Feature toggle chips ──────────────────────────────────────────────── */}
      {featureRows.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {featureRows.map(({ feature }, i) => {
            const color = FEATURE_COLORS[i % FEATURE_COLORS.length];
            const isVisible = visibleIds.has(feature.id);
            return (
              <button
                key={feature.id}
                onClick={() => toggleFeature(feature.id)}
                aria-pressed={isVisible}
                title={`${feature.feature_type}: ${feature.name}`}
                className="flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-all duration-200"
                style={{
                  borderColor: color,
                  backgroundColor: isVisible ? `${color}22` : 'transparent',
                  color: isVisible ? color : '#9CA3AF',
                  opacity: isVisible ? 1 : 0.5,
                }}
              >
                <span
                  className="inline-block h-2 w-2 flex-shrink-0 rounded-full"
                  style={{ backgroundColor: isVisible ? color : '#D1D5DB' }}
                />
                {feature.name}
              </button>
            );
          })}
        </div>
      )}

      {/* ── Chart ────────────────────────────────────────────────────────────── */}
      <div className="rounded-lg border bg-white p-4 shadow-sm">
        {chartData.length === 0 ? (
          <div className="flex h-64 items-center justify-center text-sm text-gray-400">
            No expression data available for this dataset.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={420}>
            <LineChart
              data={chartData}
              margin={{ top: 12, right: 32, left: 20, bottom: 40 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />

              <XAxis
                dataKey="label"
                tick={{ fontSize: 11, fill: '#6B7280' }}
                tickLine={{ stroke: '#D1D5DB' }}
                axisLine={{ stroke: '#D1D5DB' }}
                label={{
                  value: hasTimepoints ? 'Timepoint' : 'Sample',
                  position: 'insideBottom',
                  offset: -12,
                  fontSize: 12,
                  fill: '#6B7280',
                }}
              />

              <YAxis
                scale={scaleType}
                domain={yDomain}
                allowDataOverflow
                tick={{ fontSize: 11, fill: '#6B7280' }}
                tickLine={{ stroke: '#D1D5DB' }}
                axisLine={{ stroke: '#D1D5DB' }}
                tickFormatter={formatTick}
                label={{
                  value: 'Expression',
                  angle: -90,
                  position: 'insideLeft',
                  offset: 8,
                  fontSize: 12,
                  fill: '#6B7280',
                }}
              />

              <Tooltip
                contentStyle={{
                  fontSize: 12,
                  border: '1px solid #E5E7EB',
                  borderRadius: '8px',
                  boxShadow: '0 4px 6px -1px rgba(0,0,0,0.1)',
                  padding: '8px 12px',
                }}
                formatter={(value: unknown, name: string) => {
                  const displayValue =
                    typeof value === 'number' ? value.toFixed(4) : '–';
                  return [displayValue, name];
                }}
              />

              {featureRows.map(({ feature }, i) => {
                if (!visibleIds.has(feature.id)) return null;
                const color = FEATURE_COLORS[i % FEATURE_COLORS.length];
                return (
                  <Line
                    key={feature.id}
                    type="monotone"
                    dataKey={`f${feature.id}_mean`}
                    name={feature.name}
                    stroke={color}
                    strokeWidth={2}
                    dot={{ r: 4, fill: color, strokeWidth: 0 }}
                    activeDot={{ r: 6, fill: color, strokeWidth: 2, stroke: '#ffffff' }}
                    isAnimationActive
                    animationDuration={500}
                    animationEasing="ease-out"
                    connectNulls={false}
                  >
                    {hasErrorBars && (
                      <ErrorBar
                        dataKey={`f${feature.id}_err`}
                        direction="y"
                        strokeWidth={1.5}
                        width={6}
                        stroke={color}
                      />
                    )}
                  </Line>
                );
              })}
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>

      {/* Loading indicator for subsequent pages */}
      {loading && initialized && (
        <div className="text-center text-sm text-gray-400">
          Loading additional features…
        </div>
      )}
    </div>
  );
}
