'use client';

import dynamic from 'next/dynamic';
import { useEffect, useMemo, useState } from 'react';

// Plotly requires a browser environment; use dynamic import to skip SSR.
import type { Data, Layout } from 'plotly.js';

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false });

// ── API types ──────────────────────────────────────────────────────────────────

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

interface MatrixTimepoint {
  id: number;
  label: string;
}

interface MatrixResponse {
  dataset_id: number;
  features: MatrixFeature[];
  samples: MatrixSample[];
  /** Flat 1-D, feature-major: measurements[i * n_samples + j] */
  measurements: (number | null)[];
  timepoints: MatrixTimepoint[];
  pagination: {
    limit: number;
    offset: number;
    total_features: number;
    next_offset: number | null;
  };
}

// ── Props ──────────────────────────────────────────────────────────────────────

interface SampleMeta {
  id: number;
  name: string;
  sample_type?: string;
}

interface DatasetDistributionViewProps {
  datasetId: string;
  /** Sample list from the parent – provides sample_type for metadata grouping. */
  samples: SampleMeta[];
}

// ── Grouping types ─────────────────────────────────────────────────────────────

type GroupBy = 'none' | 'sample_type' | 'timepoint';

// ── Component ─────────────────────────────────────────────────────────────────

/**
 * Fetches a representative subset (up to 500 features) of the expression
 * matrix and renders an interactive Box-and-Whisker plot per sample column
 * using Plotly.js – entirely client-side, no backend stats required.
 *
 * A curator can:
 * - Instantly see if any sample has a shifted median or zero variance.
 * - Group boxes by Timepoint or Disease State (sample_type) to visually
 *   verify that physical files align correctly with the declared metadata.
 */
export default function DatasetDistributionView({
  datasetId,
  samples,
}: DatasetDistributionViewProps) {
  const [matrixData, setMatrixData] = useState<MatrixResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [groupBy, setGroupBy] = useState<GroupBy>('none');

  // ── Data fetch ──────────────────────────────────────────────────────────────

  useEffect(() => {
    setLoading(true);
    setError(null);

    const controller = new AbortController();
    const { signal } = controller;

    // Fetch the first 500 features as a representative sample for distribution QA.
    fetch(
      `/api/matrix-proxy?datasetId=${encodeURIComponent(datasetId)}&limit=500&offset=0`,
      { signal }
    )
      .then(async (res) => {
        if (!res.ok) {
          let message = `Matrix fetch failed (HTTP ${res.status})`;
          try {
            const body = await res.json();
            if (body && typeof body === 'object') {
              const detail =
                (body as Record<string, unknown>).detail ??
                (body as Record<string, unknown>).error;
              if (typeof detail === 'string' && detail.trim()) {
                message = `Matrix fetch failed: ${detail}`;
              }
            }
          } catch {
            // Ignore JSON parse errors and fall back to the status-based message.
          }
          throw new Error(message);
        }
        return res.json() as Promise<MatrixResponse>;
      })
      .then((data) => setMatrixData(data))
      .catch((err: unknown) => {
        if (err instanceof Error && err.name === 'AbortError') {
          // Ignore fetch aborts triggered by effect cleanup.
          return;
        }
        setError(err instanceof Error ? err.message : 'Unknown error');
      })
      .finally(() => {
        if (!signal.aborted) {
          setLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [datasetId]);

  // ── Derived lookup maps ─────────────────────────────────────────────────────

  /** Map from sample id → sample_type (from the parent-provided sample list). */
  const sampleTypeMap = useMemo(() => {
    const m = new Map<number, string>();
    for (const s of samples) {
      if (s.sample_type) m.set(s.id, s.sample_type);
    }
    return m;
  }, [samples]);

  /** Map from timepoint id → label (from the matrix response). */
  const timepointLabelMap = useMemo(() => {
    const m = new Map<number, string>();
    for (const tp of matrixData?.timepoints ?? []) {
      m.set(tp.id, tp.label);
    }
    return m;
  }, [matrixData]);

  // ── Determine available grouping options ────────────────────────────────────

  const hasSampleTypes = useMemo(
    () => samples.some((s) => s.sample_type),
    [samples]
  );

  const hasTimepoints = useMemo(
    () => matrixData?.samples.some((s) => s.timepoint_id != null) ?? false,
    [matrixData]
  );

  // Reset groupBy to 'none' when the selected mode is no longer available
  // (e.g. dataset switches to one with no timepoints/sample types).
  useEffect(() => {
    if (groupBy === 'sample_type' && !hasSampleTypes) {
      setGroupBy('none');
    } else if (groupBy === 'timepoint' && !hasTimepoints) {
      setGroupBy('none');
    }
  }, [groupBy, hasSampleTypes, hasTimepoints]);

  // ── Per-sample value arrays (memoized independently of groupBy) ─────────────

  /**
   * Pre-compute per-sample finite measurement values in a single
   * O(n_features × n_samples) pass.  This memo only re-runs when the
   * underlying matrix data changes, not when the user toggles groupBy.
   */
  const perSample = useMemo((): number[][] => {
    if (!matrixData) return [];
    const { samples: matSamples, measurements, features } = matrixData;
    const nSamples = matSamples.length;
    const nFeatures = features.length;
    if (nSamples === 0 || nFeatures === 0) return [];

    const result: number[][] = Array.from({ length: nSamples }, () => []);
    for (let i = 0; i < nFeatures; i++) {
      for (let j = 0; j < nSamples; j++) {
        const v = measurements[i * nSamples + j];
        if (v != null && Number.isFinite(v)) result[j].push(v);
      }
    }
    return result;
  }, [matrixData]);

  // ── Build Plotly traces ─────────────────────────────────────────────────────

  const traces = useMemo((): Data[] => {
    if (!matrixData || perSample.length === 0) return [];

    const { samples: matSamples } = matrixData;

    if (groupBy === 'none') {
      // One box trace per sample column.
      return matSamples.map((s, j) => ({
        type: 'box' as const,
        name: s.name,
        y: perSample[j],
        boxpoints: 'outliers' as const,
        marker: { size: 3 },
        hovertemplate: `<b>${s.name}</b><br>value: %{y:.3f}<extra></extra>`,
      }));
    }

    // Grouped mode: aggregate per-sample raw values under their group label.
    const groupValues = new Map<string, number[]>();
    const groupOrder: string[] = [];

    for (let j = 0; j < matSamples.length; j++) {
      const s = matSamples[j];
      let label: string;

      if (groupBy === 'timepoint') {
        const tpId = s.timepoint_id;
        label =
          tpId != null
            ? (timepointLabelMap.get(tpId) ?? `Timepoint ${tpId}`)
            : 'Unassigned';
      } else {
        // groupBy === 'sample_type'
        label = sampleTypeMap.get(s.id) ?? 'Unknown';
      }

      if (!groupValues.has(label)) {
        groupValues.set(label, []);
        groupOrder.push(label);
      }
      groupValues.get(label)!.push(...perSample[j]);
    }

    return groupOrder.map((label) => ({
      type: 'box' as const,
      name: label,
      y: groupValues.get(label) ?? [],
      boxpoints: 'outliers' as const,
      marker: { size: 3 },
      hovertemplate: `<b>${label}</b><br>value: %{y:.3f}<extra></extra>`,
    }));
  }, [perSample, matrixData, groupBy, sampleTypeMap, timepointLabelMap]);

  // ── Plotly layout ───────────────────────────────────────────────────────────

  const layout = useMemo((): Partial<Layout> => {
    const nFeatures = matrixData?.features.length ?? 0;
    const totalFeatures = matrixData?.pagination.total_features ?? 0;
    const subtitle =
      nFeatures < totalFeatures
        ? ` (showing first ${nFeatures.toLocaleString()} of ${totalFeatures.toLocaleString()} features)`
        : ` (${nFeatures.toLocaleString()} features)`;

    return {
      title: {
        text: `Expression Distribution${subtitle}`,
        font: { size: 14 },
        x: 0,
        xref: 'paper',
      },
      yaxis: {
        title: { text: 'Expression Value' },
        zeroline: false,
      },
      xaxis: {
        title: {
          text:
            groupBy === 'none'
              ? 'Sample'
              : groupBy === 'timepoint'
              ? 'Timepoint'
              : 'Disease / Sample Type',
        },
        tickangle: -45,
      },
      boxmode: 'group' as const,
      margin: { t: 60, b: 120, l: 70, r: 20 },
      legend: { orientation: 'h' as const, y: -0.35 },
      autosize: true,
    };
  }, [matrixData, groupBy]);

  // ── Render ──────────────────────────────────────────────────────────────────

  if (loading) {
    return (
      <div className="flex items-center justify-center h-48 text-gray-500">
        <svg
          className="animate-spin h-6 w-6 mr-3 text-emerald-600"
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
        >
          <circle
            className="opacity-25"
            cx="12"
            cy="12"
            r="10"
            stroke="currentColor"
            strokeWidth="4"
          />
          <path
            className="opacity-75"
            fill="currentColor"
            d="M4 12a8 8 0 018-8v8H4z"
          />
        </svg>
        Loading distribution data…
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-md border border-red-200 bg-red-50 p-4 text-red-700 text-sm">
        Failed to load distribution data: {error}
      </div>
    );
  }

  if (!matrixData || matrixData.samples.length === 0) {
    return (
      <div className="rounded-md border border-gray-200 bg-gray-50 p-4 text-gray-500 text-sm">
        No matrix data available for this dataset.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* ── Controls ─────────────────────────────────────────────────────── */}
      <div className="flex items-center gap-3 flex-wrap">
        <span className="text-sm font-medium text-gray-700">Group X-axis by:</span>
        <div className="flex gap-2">
          {(
            [
              { value: 'none', label: 'None (per sample)' },
              {
                value: 'sample_type',
                label: 'Disease / Sample Type',
                disabled: !hasSampleTypes,
              },
              {
                value: 'timepoint',
                label: 'Timepoint',
                disabled: !hasTimepoints,
              },
            ] as { value: GroupBy; label: string; disabled?: boolean }[]
          ).map(({ value, label, disabled }) => (
            <button
              key={value}
              disabled={disabled}
              onClick={() => setGroupBy(value)}
              className={[
                'px-3 py-1 rounded-md text-sm border transition-colors',
                groupBy === value
                  ? 'bg-emerald-600 text-white border-emerald-600'
                  : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50',
                disabled ? 'opacity-40 cursor-not-allowed' : 'cursor-pointer',
              ].join(' ')}
            >
              {label}
            </button>
          ))}
        </div>

        <span className="ml-auto text-xs text-gray-400">
          {matrixData.samples.length} sample
          {matrixData.samples.length !== 1 ? 's' : ''},{' '}
          {matrixData.features.length.toLocaleString()} features sampled
        </span>
      </div>

      {/* ── Plot ─────────────────────────────────────────────────────────── */}
      <div className="rounded-md border border-gray-200 bg-white overflow-hidden">
        <Plot
          data={traces}
          layout={layout}
          config={{ responsive: true, displayModeBar: true, scrollZoom: false }}
          style={{ width: '100%', height: '480px' }}
          useResizeHandler
        />
      </div>

      {/* ── Outlier legend hint ───────────────────────────────────────────── */}
      <p className="text-xs text-gray-500">
        Dots represent statistical outliers (values beyond 1.5 × IQR). A
        dramatically shifted median or near-zero IQR may indicate a problematic
        sample.
      </p>
    </div>
  );
}
