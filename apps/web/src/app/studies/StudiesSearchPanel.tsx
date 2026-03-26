'use client';

import { useState, useEffect, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  LineChart,
  Line,
  Legend,
} from 'recharts';

// ---------------------------------------------------------------------------
// Types (mirrors apps/api/schemas.py)
// ---------------------------------------------------------------------------

export interface StudySummary {
  id: number;
  name: string;
  description?: string | null;
  ontology?: Record<string, unknown> | null;
  accessions?: Record<string, unknown> | null;
  created_at?: string | null;
}

interface SearchResponse {
  data: StudySummary[];
  next_cursor: number | null;
}

interface TimepointTrajectory {
  timepoint_id: number;
  timepoint_label: string;
  time_value?: string | null;
  is_control: boolean;
  mean_value?: number | null;
  normalized_value?: number | null;
  sample_values: (number | null)[];
  sample_ids: number[];
}

interface DatasetTrajectory {
  dataset_id: number;
  dataset_name: string;
  modality: string;
  time_unit?: string | null;
  feature_id: number;
  feature_name: string;
  feature_type: string;
  trajectory: TimepointTrajectory[];
}

interface StudyTrajectory {
  study_id: number;
  study_name: string;
  datasets: DatasetTrajectory[];
}

interface FeatureTrajectoryResponse {
  feature_name: string;
  total_datasets: number;
  results: StudyTrajectory[];
}

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const LINE_COLORS = [
  '#2563EB',
  '#DC2626',
  '#16A34A',
  '#D97706',
  '#7C3AED',
  '#0891B2',
  '#DB2777',
  '#65A30D',
  '#EA580C',
  '#0F766E',
];

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function useDebounce<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState<T>(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

function countByKey(
  studies: StudySummary[],
  key: string,
): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const s of studies) {
    const val = s.ontology?.[key];
    if (val != null) {
      const k = String(val);
      counts[k] = (counts[k] ?? 0) + 1;
    }
  }
  return counts;
}

function topEntries(
  counts: Record<string, number>,
  n = 8,
): { name: string; count: number }[] {
  return Object.entries(counts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, n)
    .map(([name, count]) => ({ name, count }));
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function OntologyTag({ label, value }: { label: string; value: unknown }) {
  if (value == null) return null;
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-xs border border-emerald-200">
      <span className="font-medium">{label}:</span> {String(value)}
    </span>
  );
}

function StudyResultCard({ study }: { study: StudySummary }) {
  const ont = study.ontology ?? {};
  return (
    <Link
      href={`/studies/${study.id}`}
      className="block p-3 bg-white rounded-lg border border-gray-200 shadow-sm hover:shadow-md hover:border-emerald-300 transition-all"
    >
      <p className="font-medium text-gray-900 text-sm leading-tight">
        {study.name}
      </p>
      {study.description && (
        <p className="text-xs text-gray-500 mt-1 line-clamp-2">
          {study.description}
        </p>
      )}
      <div className="flex flex-wrap gap-1 mt-2">
        {ont.organism_name != null && (
          <OntologyTag label="Organism" value={ont.organism_name} />
        )}
        {ont.modality != null && (
          <OntologyTag label="Modality" value={ont.modality} />
        )}
        {ont.tissue != null && (
          <OntologyTag label="Tissue" value={ont.tissue} />
        )}
        {ont.disease != null && (
          <OntologyTag label="Disease" value={ont.disease} />
        )}
      </div>
    </Link>
  );
}

function InfoCard({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="bg-white rounded-lg border border-gray-200 p-4 shadow-sm">
      <h3 className="text-sm font-semibold text-gray-700 mb-3">{title}</h3>
      {children}
    </div>
  );
}

function KVRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex justify-between items-center py-1 border-b border-gray-100 last:border-0">
      <span className="text-xs text-gray-500">{label}</span>
      <span className="text-xs font-medium text-gray-800">{value}</span>
    </div>
  );
}

function ChartCard({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="bg-white rounded-lg border border-gray-200 p-4 shadow-sm">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-gray-700">{title}</h3>
        {subtitle && (
          <p className="text-xs text-gray-400 mt-0.5">{subtitle}</p>
        )}
      </div>
      {children}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

export default function StudiesSearchPanel() {
  const [query, setQuery] = useState('');
  const debouncedQuery = useDebounce(query.trim(), 300);
  const hasQuery = debouncedQuery.length > 0;

  // ── Search query ──────────────────────────────────────────────────────────
  const {
    data: searchData,
    isFetching: searchFetching,
    isError: searchError,
  } = useQuery<SearchResponse>({
    queryKey: ['studies-search', debouncedQuery],
    queryFn: async () => {
      const params = new URLSearchParams({
        q: debouncedQuery,
        limit: '50',
      });
      const res = await fetch(`/api/search?${params.toString()}`);
      if (!res.ok) throw new Error('Search failed');
      return res.json();
    },
    enabled: hasQuery,
    staleTime: 30_000,
    keepPreviousData: true,
  });

  const studies = searchData?.data ?? [];

  // ── Trajectory query ──────────────────────────────────────────────────────
  const {
    data: trajectoryData,
    isFetching: trajectoryFetching,
  } = useQuery<FeatureTrajectoryResponse | null>({
    queryKey: ['studies-feature-trajectory', debouncedQuery],
    queryFn: async () => {
      const params = new URLSearchParams({ feature_name: debouncedQuery });
      const res = await fetch(`/api/features/trajectory?${params.toString()}`);
      if (!res.ok) return null;
      return res.json();
    },
    enabled: hasQuery,
    staleTime: 60_000,
    retry: false,
  });

  // ── Derived data ──────────────────────────────────────────────────────────

  const modalityCounts = useMemo(
    () => topEntries(countByKey(studies, 'modality')),
    [studies],
  );

  const secondChartData = useMemo(() => {
    if (studies.length === 0) return { key: 'tissue', entries: [] };
    // Pick the most populated ontology facet (tissue > disease > organism)
    const candidates: Array<{ key: string; label: string }> = [
      { key: 'tissue', label: 'Tissue' },
      { key: 'disease', label: 'Disease' },
      { key: 'organism_name', label: 'Organism' },
    ];
    let best = candidates[0];
    let bestCount = 0;
    for (const c of candidates) {
      const cnt = Object.keys(countByKey(studies, c.key)).length;
      if (cnt > bestCount) {
        bestCount = cnt;
        best = c;
      }
    }
    return {
      key: best.key,
      label: best.label,
      entries: topEntries(countByKey(studies, best.key)),
    };
  }, [studies]);

  const trajectoryChartSeries = useMemo(() => {
    if (!trajectoryData || trajectoryData.results.length === 0) return null;
    const lines: { key: string; color: string }[] = [];
    const pointMap: Record<string, Record<string, number | null>> = {};

    for (const study of trajectoryData.results) {
      for (const dataset of study.datasets) {
        const seriesKey = `${study.study_name} / ${dataset.dataset_name}`;
        if (!lines.find((l) => l.key === seriesKey)) {
          lines.push({
            key: seriesKey,
            color: LINE_COLORS[lines.length % LINE_COLORS.length],
          });
        }
        for (const tp of dataset.trajectory) {
          if (!pointMap[tp.timepoint_label]) {
            pointMap[tp.timepoint_label] = {};
          }
          pointMap[tp.timepoint_label][seriesKey] =
            tp.normalized_value ?? tp.mean_value ?? null;
        }
      }
    }

    const points = Object.entries(pointMap).map(([label, vals]) => ({
      label,
      ...vals,
    }));

    return { lines, points };
  }, [trajectoryData]);

  const measurementSummary = useMemo(() => {
    const organisms = countByKey(studies, 'organism_name');
    const modalities = countByKey(studies, 'modality');
    return { organisms, modalities };
  }, [studies]);

  const matrixSummary = useMemo(() => {
    const withAccessions = studies.filter(
      (s) => s.accessions && Object.keys(s.accessions).length > 0,
    );
    const accTypes = [
      ...new Set(
        withAccessions.flatMap((s) => Object.keys(s.accessions ?? {})),
      ),
    ];
    return {
      totalStudies: studies.length,
      withAccessions: withAccessions.length,
      accessionSources: accTypes.join(', ') || '—',
    };
  }, [studies]);

  // ── Render ─────────────────────────────────────────────────────────────────
  return (
    <div className="space-y-5">
      {/* Search bar */}
      <div className="relative">
        <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            className="h-4 w-4"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M21 21l-4.35-4.35M17 11A6 6 0 1 1 5 11a6 6 0 0 1 12 0z"
            />
          </svg>
        </span>
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search studies, genes, features…"
          className="w-full pl-9 pr-10 py-2.5 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-emerald-400 focus:border-transparent bg-white shadow-sm"
        />
        {searchFetching && (
          <span className="absolute right-3 top-1/2 -translate-y-1/2">
            <svg
              className="animate-spin h-4 w-4 text-emerald-500"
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
                d="M4 12a8 8 0 018-8v8z"
              />
            </svg>
          </span>
        )}
      </div>

      {/* Results panel — only shown when there's a query */}
      {hasQuery && (
        <>
          {/* Error state */}
          {searchError && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              Search failed. Please try again.
            </div>
          )}

          {/* Empty state */}
          {!searchFetching && !searchError && studies.length === 0 && (
            <div className="rounded-lg border border-gray-200 bg-gray-50 p-6 text-center text-sm text-gray-500">
              No studies found for &ldquo;{debouncedQuery}&rdquo;.
            </div>
          )}

          {/* Results */}
          {studies.length > 0 && (
            <>
              {/* ── Matched studies ────────────────────────────────────────── */}
              <section>
                <h2 className="text-sm font-semibold text-gray-700 mb-2">
                  Matched Studies{' '}
                  <span className="font-normal text-gray-400">
                    ({studies.length}
                    {searchData?.next_cursor != null ? '+' : ''})
                  </span>
                </h2>
                <div className="grid grid-cols-1 gap-2 max-h-72 overflow-y-auto pr-1">
                  {studies.map((s) => (
                    <StudyResultCard key={s.id} study={s} />
                  ))}
                </div>
              </section>

              {/* ── Measurement info + Matrix info ─────────────────────────── */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <InfoCard title="Measurement Info">
                  {Object.keys(measurementSummary.modalities).length > 0 ? (
                    <>
                      {Object.entries(measurementSummary.modalities).map(
                        ([mod, n]) => (
                          <KVRow
                            key={mod}
                            label={mod}
                            value={`${n} stud${n === 1 ? 'y' : 'ies'}`}
                          />
                        ),
                      )}
                    </>
                  ) : (
                    <p className="text-xs text-gray-400">
                      No modality info available.
                    </p>
                  )}
                  {Object.keys(measurementSummary.organisms).length > 0 && (
                    <div className="mt-3 pt-2 border-t border-gray-100">
                      <p className="text-xs font-medium text-gray-500 mb-1">
                        Organisms
                      </p>
                      {Object.entries(measurementSummary.organisms).map(
                        ([org, n]) => (
                          <KVRow key={org} label={org} value={n} />
                        ),
                      )}
                    </div>
                  )}
                </InfoCard>

                <InfoCard title="Matrix Info">
                  <KVRow label="Studies matched" value={matrixSummary.totalStudies} />
                  <KVRow
                    label="With public accessions"
                    value={matrixSummary.withAccessions}
                  />
                  {matrixSummary.accessionSources !== '—' && (
                    <KVRow
                      label="Repositories"
                      value={matrixSummary.accessionSources}
                    />
                  )}
                  {trajectoryData != null && (
                    <KVRow
                      label={`Datasets with "${trajectoryData.feature_name}"`}
                      value={trajectoryData.total_datasets}
                    />
                  )}
                </InfoCard>
              </div>

              {/* ── Visualizations ─────────────────────────────────────────── */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {/* Chart 1: Modality distribution */}
                <ChartCard
                  title="Modality Distribution"
                  subtitle="Studies per measurement modality"
                >
                  {modalityCounts.length > 0 ? (
                    <ResponsiveContainer width="100%" height={200}>
                      <BarChart
                        data={modalityCounts}
                        margin={{ top: 4, right: 8, left: -20, bottom: 4 }}
                      >
                        <CartesianGrid
                          strokeDasharray="3 3"
                          stroke="#e5e7eb"
                          vertical={false}
                        />
                        <XAxis
                          dataKey="name"
                          tick={{ fontSize: 11, fill: '#6b7280' }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <YAxis
                          allowDecimals={false}
                          tick={{ fontSize: 11, fill: '#6b7280' }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <Tooltip
                          contentStyle={{
                            fontSize: 12,
                            borderRadius: 8,
                            border: '1px solid #e5e7eb',
                            boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
                          }}
                          cursor={{ fill: '#f0fdf4' }}
                        />
                        <Bar
                          dataKey="count"
                          fill="#10b981"
                          radius={[4, 4, 0, 0]}
                          maxBarSize={48}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  ) : (
                    <p className="text-xs text-gray-400 py-8 text-center">
                      No modality data available.
                    </p>
                  )}
                </ChartCard>

                {/* Chart 2: Trajectory (if found) or ontology distribution */}
                {trajectoryChartSeries ? (
                  <ChartCard
                    title={`Expression Trajectory: ${trajectoryData?.feature_name ?? debouncedQuery}`}
                    subtitle="Control-normalized expression across studies"
                  >
                    <ResponsiveContainer width="100%" height={200}>
                      <LineChart
                        data={trajectoryChartSeries.points}
                        margin={{ top: 4, right: 8, left: -20, bottom: 4 }}
                      >
                        <CartesianGrid
                          strokeDasharray="3 3"
                          stroke="#e5e7eb"
                          vertical={false}
                        />
                        <XAxis
                          dataKey="label"
                          tick={{ fontSize: 10, fill: '#6b7280' }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <YAxis
                          tick={{ fontSize: 11, fill: '#6b7280' }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <Tooltip
                          contentStyle={{
                            fontSize: 11,
                            borderRadius: 8,
                            border: '1px solid #e5e7eb',
                            boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
                          }}
                        />
                        <Legend
                          iconSize={8}
                          wrapperStyle={{ fontSize: 10 }}
                        />
                        {trajectoryChartSeries.lines.map((line) => (
                          <Line
                            key={line.key}
                            type="monotone"
                            dataKey={line.key}
                            stroke={line.color}
                            dot={{ r: 3 }}
                            activeDot={{ r: 5 }}
                            connectNulls
                            strokeWidth={2}
                          />
                        ))}
                      </LineChart>
                    </ResponsiveContainer>
                  </ChartCard>
                ) : (
                  <ChartCard
                    title={`${secondChartData.label ?? 'Ontology'} Distribution`}
                    subtitle={`Studies by ${(secondChartData.label ?? 'ontology').toLowerCase()}`}
                  >
                    {trajectoryFetching ? (
                      <div className="flex items-center justify-center py-8">
                        <svg
                          className="animate-spin h-5 w-5 text-emerald-400"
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
                            d="M4 12a8 8 0 018-8v8z"
                          />
                        </svg>
                      </div>
                    ) : secondChartData.entries.length > 0 ? (
                      <ResponsiveContainer width="100%" height={200}>
                        <BarChart
                          data={secondChartData.entries}
                          margin={{ top: 4, right: 8, left: -20, bottom: 4 }}
                        >
                          <CartesianGrid
                            strokeDasharray="3 3"
                            stroke="#e5e7eb"
                            vertical={false}
                          />
                          <XAxis
                            dataKey="name"
                            tick={{ fontSize: 10, fill: '#6b7280' }}
                            axisLine={false}
                            tickLine={false}
                          />
                          <YAxis
                            allowDecimals={false}
                            tick={{ fontSize: 11, fill: '#6b7280' }}
                            axisLine={false}
                            tickLine={false}
                          />
                          <Tooltip
                            contentStyle={{
                              fontSize: 12,
                              borderRadius: 8,
                              border: '1px solid #e5e7eb',
                              boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
                            }}
                            cursor={{ fill: '#f0fdf4' }}
                          />
                          <Bar
                            dataKey="count"
                            fill="#6366f1"
                            radius={[4, 4, 0, 0]}
                            maxBarSize={48}
                          />
                        </BarChart>
                      </ResponsiveContainer>
                    ) : (
                      <p className="text-xs text-gray-400 py-8 text-center">
                        No ontology data available.
                      </p>
                    )}
                  </ChartCard>
                )}
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
