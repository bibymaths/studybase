'use client';

import { useState, useMemo, useCallback, useRef, useEffect, Suspense } from 'react';
import { useQuery, keepPreviousData } from '@tanstack/react-query';
import { useRouter, useSearchParams, usePathname } from 'next/navigation';
import Link from 'next/link';
import styles from './StudiesSearchPanel.module.css';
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
  Cell,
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

interface DatasetMatchField {
  field: string;
  snippet: string;
}

interface DatasetMatch {
  dataset_id: number;
  dataset_name: string;
  study_id: number | null;
  modality: string | null;
  match_type: 'dataset' | 'feature' | 'sample';
  matched_fields: DatasetMatchField[];
}

interface MeasurementType {
  measurement_type: string;
  count: number;
}

interface MeasurementInfo {
  total_datasets: number;
  modality_counts: Record<string, number>;
  measurement_types: MeasurementType[];
}

interface MatrixInfo {
  total_datasets: number;
  datasets_with_accessions: number;
  accession_sources: string[];
  modalities_present: string[];
}

interface ModalityEntry {
  modality: string;
  count: number;
}

interface TissueEntry {
  tissue: string;
  count: number;
}

interface MatchSummary {
  total_studies: number;
  total_dataset_matches: number;
  total_datasets: number;
}

interface SearchResponse {
  query: string;
  data: StudySummary[];
  next_cursor: number | null;
  match_summary?: MatchSummary;
  dataset_matches?: DatasetMatch[];
  measurement_info?: MeasurementInfo;
  matrix_info?: MatrixInfo;
  modality_distribution?: ModalityEntry[];
  tissue_distribution?: TissueEntry[];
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

interface OntologyFilter {
  key: string;
  value: string;
  label: string;
}

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const LINE_COLORS = [
  '#2563EB', '#DC2626', '#16A34A', '#D97706', '#7C3AED',
  '#0891B2', '#DB2777', '#65A30D', '#EA580C', '#0F766E',
];

const CHART_TOOLTIP_STYLE = {
  fontSize: 12,
  borderRadius: 8,
  border: '1px solid #e5e7eb',
  boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
};

const INITIAL_VISIBLE = 8;
const DEBOUNCE_MS = 400;
const MIN_QUERY_CHARS = 2;

// Search field definitions for the Filters sidebar
const ALL_SEARCH_FIELDS = ['study', 'dataset', 'modality', 'description', 'samples', 'features'] as const;
type SearchField = typeof ALL_SEARCH_FIELDS[number];

const FIELD_LABELS: Record<SearchField, string> = {
  study: 'Study',
  dataset: 'Dataset',
  modality: 'Modality',
  description: 'Description',
  samples: 'Samples',
  features: 'Features',
};

// ---------------------------------------------------------------------------
// Telemetry
// ---------------------------------------------------------------------------

/**
 * Emits a lightweight custom DOM event so any analytics layer can listen
 * without coupling this component to a specific analytics vendor.
 */
function emitTelemetry(
  event: 'search' | 'result_click' | 'zero_results' | 'filter_applied',
  payload: Record<string, unknown>,
) {
  try {
    window.dispatchEvent(new CustomEvent(`studybase:${event}`, { detail: payload }));
  } catch (err) {
    if (process.env.NODE_ENV === 'development') {
      console.warn('Telemetry dispatch failed:', err);
    }
  }
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function countByKey(studies: StudySummary[], key: string): Record<string, number> {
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

function topEntries(counts: Record<string, number>, n = 8): { name: string; count: number }[] {
  return Object.entries(counts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, n)
    .map(([name, count]) => ({ name, count }));
}

/** Pick the ontology facet with the most distinct values for the 2nd chart. */
function bestOntologyFacet(studies: StudySummary[]): { key: string; label: string } {
  const candidates: Array<{ key: string; label: string }> = [
    { key: 'tissue', label: 'Tissue' },
    { key: 'disease', label: 'Disease' },
    { key: 'organism_name', label: 'Organism' },
    { key: 'condition', label: 'Condition' },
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
  return best;
}

// ---------------------------------------------------------------------------
// Spinner (fixed sizes to avoid dynamic Tailwind class purging)
// ---------------------------------------------------------------------------

function Spinner({ small = false }: { small?: boolean }) {
  return (
    <svg
      aria-hidden="true"
      style={{ width: small ? '1rem' : '1.25rem', height: small ? '1rem' : '1.25rem' }}
      className="animate-spin text-emerald-500"
      xmlns="http://www.w3.org/2000/svg"
      fill="none"
      viewBox="0 0 24 24"
    >
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
    </svg>
  );
}

// ---------------------------------------------------------------------------
// AccessibleFilterPills — keyboard-accessible alternative to chart bar clicks
// ---------------------------------------------------------------------------

function AccessibleFilterPills({
  facetKey,
  facetLabel,
  entries,
  activeFilter,
  onToggle,
}: {
  facetKey: string;
  facetLabel: string;
  entries: { name: string; count: number }[];
  activeFilter: OntologyFilter | null;
  onToggle: (f: OntologyFilter) => void;
}) {
  return (
    <ul
      className="flex flex-wrap gap-1.5 mt-2"
      aria-label={`Filter by ${facetLabel.toLowerCase()}`}
    >
      {entries.map((e) => {
        const isActive = activeFilter?.key === facetKey && activeFilter.value === e.name;
        return (
          <li key={e.name}>
            <button
              type="button"
              aria-pressed={isActive}
              onClick={() => onToggle({ key: facetKey, value: e.name, label: facetLabel })}
              className={`px-2.5 py-0.5 text-xs rounded-full border transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400 ${
                isActive
                  ? 'bg-emerald-600 text-white border-emerald-600'
                  : 'bg-white text-gray-600 border-gray-300 hover:border-emerald-400 hover:text-emerald-700'
              }`}
            >
              {e.name} <span className="opacity-70">({e.count})</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

// ---------------------------------------------------------------------------
// OntologyTag — plain display or clickable toggle
// ---------------------------------------------------------------------------

function OntologyTag({
  label,
  value,
  active,
  onClick,
}: {
  label: string;
  value: unknown;
  active?: boolean;
  onClick?: () => void;
}) {
  if (value == null) return null;
  const base =
    'inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs border transition-colors';
  const activeStyle = 'bg-emerald-600 text-white border-emerald-600';
  const idleStyle =
    'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100';

  if (onClick) {
    return (
      <button
        type="button"
        aria-pressed={active}
        onClick={onClick}
        className={`${base} ${active ? activeStyle : idleStyle} cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400`}
      >
        <span className="font-medium">{label}:</span> {String(value)}
      </button>
    );
  }
  return (
    <span className={`${base} ${idleStyle}`}>
      <span className="font-medium">{label}:</span> {String(value)}
    </span>
  );
}

// ---------------------------------------------------------------------------
// StudyResultCard
// ---------------------------------------------------------------------------

function StudyResultCard({
  study,
  activeFilter,
  onTagClick,
  onResultClick,
}: {
  study: StudySummary;
  activeFilter: OntologyFilter | null;
  onTagClick: (filter: OntologyFilter) => void;
  onResultClick: (studyId: number) => void;
}) {
  const ont = study.ontology ?? {};
  const tagDefs: Array<{ key: string; label: string }> = [
    { key: 'organism_name', label: 'Organism' },
    { key: 'modality', label: 'Modality' },
    { key: 'tissue', label: 'Tissue' },
    { key: 'disease', label: 'Disease' },
  ].filter(({ key }) => ont[key] != null);

  return (
    <article className="p-3 bg-white rounded-lg border border-gray-200 shadow-sm hover:shadow-md hover:border-emerald-300 transition-all">
      <Link
        href={`/studies/${study.id}`}
        className="block focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400 focus-visible:rounded"
        aria-label={`Open study: ${study.name}`}
        onClick={() => onResultClick(study.id)}
      >
        <p className="font-medium text-gray-900 text-sm leading-tight">{study.name}</p>
        {study.description && (
          <p className="text-xs text-gray-500 mt-1 line-clamp-2">{study.description}</p>
        )}
      </Link>
      {tagDefs.length > 0 && (
        <ul className="flex flex-wrap gap-1 mt-2" aria-label="Ontology tags">
          {tagDefs.map(({ key, label }) => (
            <li key={key}>
              <OntologyTag
                label={label}
                value={ont[key]}
                active={
                  activeFilter?.key === key && activeFilter?.value === String(ont[key])
                }
                onClick={() =>
                  onTagClick({ key, value: String(ont[key]), label })
                }
              />
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}

// ---------------------------------------------------------------------------
// Primitive card components
// ---------------------------------------------------------------------------

function InfoCard({ title, children }: { title: string; children: React.ReactNode }) {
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
  ariaLabel,
  children,
}: {
  title: string;
  subtitle?: string;
  ariaLabel?: string;
  children: React.ReactNode;
}) {
  return (
    <section
      className="bg-white rounded-lg border border-gray-200 p-4 shadow-sm"
      aria-label={ariaLabel ?? title}
    >
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-gray-700">{title}</h3>
        {subtitle && <p className="text-xs text-gray-400 mt-0.5">{subtitle}</p>}
      </div>
      {children}
    </section>
  );
}

// ---------------------------------------------------------------------------
// FiltersSidebar — collapsible left panel with field-scope checkboxes
// ---------------------------------------------------------------------------

function FiltersSidebar({
  open,
  enabledFields,
  onToggleField,
}: {
  open: boolean;
  enabledFields: Set<SearchField>;
  onToggleField: (field: SearchField) => void;
}) {
  return (
    <aside
      id="search-filters-sidebar"
      aria-label="Search field filters"
      aria-hidden={!open}
      // @ts-expect-error — inert is a valid HTML attribute (WHATWG spec) not yet in React's TS types
      inert={!open ? '' : undefined}
      className={`${styles.filtersSidebar} ${open ? styles.filtersSidebarOpen : styles.filtersSidebarClosed}`}
    >
      {/* Inner container — fixed width so content doesn't reflow while animating */}
      <div className="w-[210px] bg-white border border-gray-200 rounded-lg p-4 shadow-sm">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">Filters</h2>
        <p className="text-xs text-gray-400 mb-3 leading-tight">
          Select which fields are included in the global search.
        </p>
        <ul className="space-y-2" role="group" aria-label="Search scope filters">
          {ALL_SEARCH_FIELDS.map((field) => (
            <li key={field}>
              <label className={styles.clCheckbox}>
                <input
                  type="checkbox"
                  checked={enabledFields.has(field)}
                  onChange={() => onToggleField(field)}
                  aria-label={`Include ${FIELD_LABELS[field]} in search`}
                />
                <span className="text-sm text-gray-700">{FIELD_LABELS[field]}</span>
              </label>
            </li>
          ))}
        </ul>
        {enabledFields.size === 0 && (
          <p className="mt-3 text-xs text-amber-600 bg-amber-50 border border-amber-200 rounded px-2 py-1.5">
            No fields selected. All results are hidden.
          </p>
        )}
        {enabledFields.size > 0 && enabledFields.size < ALL_SEARCH_FIELDS.length && (
          <p className="mt-3 text-xs text-blue-600">
            Searching {enabledFields.size} of {ALL_SEARCH_FIELDS.length} fields.
          </p>
        )}
      </div>
    </aside>
  );
}

// ---------------------------------------------------------------------------
// Inner component — uses useSearchParams, must live inside a Suspense boundary
// ---------------------------------------------------------------------------

function StudiesSearchPanelInner() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  // ── Sidebar open/close state ─────────────────────────────────────────────
  const [sidebarOpen, setSidebarOpen] = useState(true);

  // ── Enabled search fields (filter state) — initialized from URL ──────────
  const urlFields = searchParams.get('fields');
  const [enabledFields, setEnabledFields] = useState<Set<SearchField>>(() => {
    if (!urlFields) return new Set(ALL_SEARCH_FIELDS);
    // _none sentinel means all checkboxes unchecked
    if (urlFields === '_none') return new Set<SearchField>();
    const parsed = urlFields.split(',').filter(
      (f): f is SearchField => (ALL_SEARCH_FIELDS as readonly string[]).includes(f),
    );
    return parsed.length > 0 ? new Set(parsed) : new Set(ALL_SEARCH_FIELDS);
  });

  // Sync URL → enabledFields on external navigation (back/forward)
  const ownFieldsUrlChangeRef = useRef(false);
  useEffect(() => {
    if (ownFieldsUrlChangeRef.current) {
      ownFieldsUrlChangeRef.current = false;
      return;
    }
    if (!urlFields) {
      setEnabledFields(new Set(ALL_SEARCH_FIELDS));
    } else if (urlFields === '_none') {
      setEnabledFields(new Set<SearchField>());
    } else {
      const parsed = urlFields.split(',').filter(
        (f): f is SearchField => (ALL_SEARCH_FIELDS as readonly string[]).includes(f),
      );
      setEnabledFields(parsed.length > 0 ? new Set(parsed) : new Set(ALL_SEARCH_FIELDS));
    }
  }, [urlFields]);

  // Toggle a search field and update URL
  const toggleField = useCallback(
    (field: SearchField) => {
      setEnabledFields((prev) => {
        const next = new Set(prev);
        if (next.has(field)) {
          next.delete(field);
        } else {
          next.add(field);
        }
        const allEnabled = ALL_SEARCH_FIELDS.every((f) => next.has(f));
        const params = new URLSearchParams(searchParams.toString());
        if (allEnabled) {
          // All selected — remove the param (default behavior)
          params.delete('fields');
        } else if (next.size === 0) {
          // None selected — use _none sentinel so reload/back reproduces the state
          params.set('fields', '_none');
        } else {
          params.set('fields', [...next].sort().join(','));
        }
        ownFieldsUrlChangeRef.current = true;
        const query = params.toString();
        router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
        return next;
      });
    },
    [searchParams, pathname, router],
  );

  // ── Sync query with URL ───────────────────────────────────────────────────
  const urlQuery = searchParams.get('q') ?? '';
  const [inputValue, setInputValue] = useState(urlQuery);
  const [committedQuery, setCommittedQuery] = useState(urlQuery);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Track URL changes we pushed ourselves so the sync effect ignores them.
  const ownUrlChangeRef = useRef(false);

  // Sync input + committed state when URL changes externally (back/forward navigation).
  useEffect(() => {
    if (ownUrlChangeRef.current) {
      ownUrlChangeRef.current = false;
      return;
    }
    if (debounceRef.current) clearTimeout(debounceRef.current);
    setInputValue(urlQuery);
    setCommittedQuery(urlQuery);
  }, [urlQuery]);

  // Clear any pending debounce timer when the component unmounts.
  useEffect(() => {
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, []);

  const handleInputChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const val = e.target.value;
      setInputValue(val);
      if (debounceRef.current) clearTimeout(debounceRef.current);
      debounceRef.current = setTimeout(() => {
        const trimmed = val.trim();
        setCommittedQuery(trimmed);
        const params = new URLSearchParams(searchParams.toString());
        if (trimmed) {
          params.set('q', trimmed);
        } else {
          params.delete('q');
        }
        ownUrlChangeRef.current = true;
        const qs = params.toString();
        router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
      }, DEBOUNCE_MS);
    },
    [router, pathname, searchParams],
  );

  const handleClear = useCallback(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    setInputValue('');
    setCommittedQuery('');
    const params = new URLSearchParams(searchParams.toString());
    params.delete('q');
    ownUrlChangeRef.current = true;
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }, [router, pathname, searchParams]);

  const hasQuery = committedQuery.length >= MIN_QUERY_CHARS;

  // ── Cross-filter state ───────────────────────────────────────────────────
  const [activeFilter, setActiveFilter] = useState<OntologyFilter | null>(null);
  const toggleFilter = useCallback(
    (f: OntologyFilter) => {
      setActiveFilter((prev) =>
        prev?.key === f.key && prev?.value === f.value ? null : f,
      );
      emitTelemetry('filter_applied', { key: f.key, value: f.value, query: committedQuery });
    },
    [committedQuery],
  );
  const clearFilter = useCallback(() => setActiveFilter(null), []);

  // ── Pagination state ─────────────────────────────────────────────────────
  const [visibleCount, setVisibleCount] = useState(INITIAL_VISIBLE);

  // Reset pagination + filter when query changes (via useEffect, not during render)
  useEffect(() => {
    setVisibleCount(INITIAL_VISIBLE);
    setActiveFilter(null);
  }, [committedQuery]);

  // ── Telemetry timing ref ──────────────────────────────────────────────────
  const searchStartRef = useRef<number>(0);

  // ── Search query (with request cancellation via signal) ───────────────────
  const fieldsKey = [...enabledFields].sort().join(',');
  const {
    data: searchData,
    isFetching: searchFetching,
    isError: searchError,
    isSuccess: searchSuccess,
  } = useQuery<SearchResponse>({
    queryKey: ['studies-search', committedQuery, fieldsKey],
    queryFn: async ({ signal }) => {
      searchStartRef.current = performance.now();
      const params = new URLSearchParams({ q: committedQuery, limit: '50' });
      // Only pass `fields` when not all fields are selected (backend defaults to all)
      const allEnabled = ALL_SEARCH_FIELDS.every((f) => enabledFields.has(f));
      if (!allEnabled && enabledFields.size > 0) {
        params.set('fields', fieldsKey);
      } else if (enabledFields.size === 0) {
        // No fields selected — signal backend to skip all field searches
        params.set('fields', '_none');
      }
      const res = await fetch(`/api/search?${params.toString()}`, { signal });
      if (!res.ok) throw new Error(`Search failed: ${res.status}`);
      const data: SearchResponse = await res.json();
      const latencyMs = Math.round(performance.now() - searchStartRef.current);
      emitTelemetry('search', {
        query: committedQuery,
        resultCount: data.data.length,
        hasNextPage: data.next_cursor != null,
        latencyMs,
        fields: fieldsKey,
      });
      if (data.data.length === 0) {
        emitTelemetry('zero_results', { query: committedQuery, latencyMs });
      }
      return data;
    },
    enabled: hasQuery,
    staleTime: 30_000,
    placeholderData: keepPreviousData,
  });

  const allStudies = searchData?.data ?? [];

  // ── Trajectory query (with request cancellation) ──────────────────────────
  const {
    data: trajectoryData,
    isFetching: trajectoryFetching,
    isError: trajectoryIsError,
    error: trajectoryError,
  } =
    useQuery<FeatureTrajectoryResponse | null, Error>({
      queryKey: ['studies-feature-trajectory', committedQuery],
      queryFn: async ({ signal }) => {
        const params = new URLSearchParams({ feature_name: committedQuery });
        const res = await fetch(`/api/features/trajectory?${params.toString()}`, { signal });
        if (res.status === 400) {
          // 400 typically means multiple measurement types exist and one must be specified.
          // Surface this rather than silently falling back to the ontology chart.
          let errorDetail: string | undefined;
          try {
            const body = await res.json() as { detail?: string; message?: string };
            errorDetail = body.detail ?? body.message;
          } catch {
            // ignore JSON parse errors
          }
          throw new Error(errorDetail ?? 'Unable to load feature trajectory (bad request).');
        }
        if (!res.ok) return null;
        return res.json();
      },
      enabled: hasQuery,
      staleTime: 60_000,
      retry: false,
    });

  // ── Filtered + paginated studies ──────────────────────────────────────────
  const filteredStudies = useMemo(() => {
    if (!activeFilter) return allStudies;
    return allStudies.filter(
      (s) => String(s.ontology?.[activeFilter.key] ?? '') === activeFilter.value,
    );
  }, [allStudies, activeFilter]);

  const visibleStudies = filteredStudies.slice(0, visibleCount);
  const hasMore = visibleCount < filteredStudies.length;

  // ── Enriched data from backend (preferred) with client-side fallbacks ──────
  // Modality distribution: prefer backend dataset-level data, fall back to ontology
  const modalityCounts = useMemo(() => {
    const backendDist = searchData?.modality_distribution;
    if (backendDist && backendDist.length > 0) {
      return backendDist.map(({ modality, count }) => ({ name: modality, count }));
    }
    return topEntries(countByKey(allStudies, 'modality'));
  }, [searchData, allStudies]);

  // Tissue distribution: prefer backend data, fall back to ontology
  const tissueCounts = useMemo(() => {
    const backendDist = searchData?.tissue_distribution;
    if (backendDist && backendDist.length > 0) {
      return backendDist.slice(0, 8).map(({ tissue, count }) => ({ name: tissue, count }));
    }
    return topEntries(countByKey(allStudies, 'tissue'));
  }, [searchData, allStudies]);

  const secondFacet = useMemo(
    () =>
      allStudies.length > 0
        ? bestOntologyFacet(allStudies)
        : { key: 'tissue', label: 'Tissue' },
    [allStudies],
  );

  const secondChartEntries = useMemo(() => {
    // If we have tissue data from the backend, use it for the tissue facet
    if (secondFacet.key === 'tissue' && tissueCounts.length > 0) {
      return tissueCounts;
    }
    return topEntries(countByKey(allStudies, secondFacet.key));
  }, [allStudies, secondFacet.key, tissueCounts]);

  const trajectoryChartSeries = useMemo(() => {
    if (!trajectoryData || trajectoryData.results.length === 0) return null;
    const lines: { key: string; color: string }[] = [];
    const pointMap: Record<string, Record<string, number | null>> = {};
    // Track average insertion index per timepoint label to produce a stable sort order
    // even when datasets have different or overlapping timepoint label sets.
    const labelIndexSum: Record<string, number> = {};
    const labelIndexCount: Record<string, number> = {};

    for (const study of trajectoryData.results) {
      for (const dataset of study.datasets) {
        const seriesKey = `${study.study_name} / ${dataset.dataset_name}`;
        if (!lines.find((l) => l.key === seriesKey)) {
          lines.push({ key: seriesKey, color: LINE_COLORS[lines.length % LINE_COLORS.length] });
        }
        dataset.trajectory.forEach((tp, i) => {
          if (!pointMap[tp.timepoint_label]) pointMap[tp.timepoint_label] = {};
          pointMap[tp.timepoint_label][seriesKey] = tp.normalized_value ?? tp.mean_value ?? null;
          labelIndexSum[tp.timepoint_label] = (labelIndexSum[tp.timepoint_label] ?? 0) + i;
          labelIndexCount[tp.timepoint_label] = (labelIndexCount[tp.timepoint_label] ?? 0) + 1;
        });
      }
    }

    const points = Object.entries(pointMap)
      .map(([label, vals]) => ({ label, ...vals }))
      .sort((a, b) => {
        const avgA = (labelIndexSum[a.label] ?? 0) / (labelIndexCount[a.label] ?? 1);
        const avgB = (labelIndexSum[b.label] ?? 0) / (labelIndexCount[b.label] ?? 1);
        return avgA - avgB;
      });
    return { lines, points };
  }, [trajectoryData]);

  // Measurement info: prefer backend data, fall back to ontology-derived
  const measurementSummary = useMemo(() => {
    const backendMi = searchData?.measurement_info;
    if (backendMi) {
      return {
        organisms: countByKey(allStudies, 'organism_name'),
        modalities: backendMi.modality_counts,
        measurementTypes: backendMi.measurement_types,
        totalDatasets: backendMi.total_datasets,
      };
    }
    return {
      organisms: countByKey(allStudies, 'organism_name'),
      modalities: countByKey(allStudies, 'modality'),
      measurementTypes: [],
      totalDatasets: 0,
    };
  }, [searchData, allStudies]);

  // Matrix info: prefer backend data
  const matrixSummary = useMemo(() => {
    const backendMxi = searchData?.matrix_info;
    if (backendMxi) {
      return {
        totalStudies: searchData?.match_summary?.total_studies ?? allStudies.length,
        totalDatasets: backendMxi.total_datasets,
        withAccessions: backendMxi.datasets_with_accessions,
        accessionSources: backendMxi.accession_sources.join(', ') || '—',
        modalitiesPresent: backendMxi.modalities_present.join(', ') || '—',
      };
    }
    const withAccessions = allStudies.filter(
      (s) => s.accessions && Object.keys(s.accessions).length > 0,
    );
    const accTypes = [
      ...new Set(withAccessions.flatMap((s) => Object.keys(s.accessions ?? {}))),
    ];
    return {
      totalStudies: allStudies.length,
      totalDatasets: 0,
      withAccessions: withAccessions.length,
      accessionSources: accTypes.join(', ') || '—',
      modalitiesPresent: '—',
    };
  }, [searchData, allStudies]);

  // Dataset matches from backend (capped for display)
  const datasetMatches = searchData?.dataset_matches ?? [];
  const matchSummary = searchData?.match_summary;

  // ── Render ─────────────────────────────────────────────────────────────────
  return (
    <div className="space-y-4">
      {/* ── Search bar row: toggle button + search input ─────────────────────── */}
      <div className="flex items-start gap-2">
        {/* Filters toggle button */}
        <button
          type="button"
          aria-label={sidebarOpen ? 'Close Filters panel' : 'Open Filters panel'}
          aria-expanded={sidebarOpen}
          aria-controls="search-filters-sidebar"
          onClick={() => setSidebarOpen((o) => !o)}
          title={sidebarOpen ? 'Close Filters' : 'Open Filters'}
          className="mt-1 flex items-center gap-1.5 px-2.5 py-2 rounded-lg border border-gray-200 bg-white text-gray-600 hover:border-emerald-400 hover:text-emerald-700 hover:bg-emerald-50 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400 shrink-0 text-xs font-medium"
        >
          {/* Filter funnel icon */}
          <svg
            xmlns="http://www.w3.org/2000/svg"
            style={{ width: 14, height: 14 }}
            viewBox="0 0 20 20"
            fill="currentColor"
            aria-hidden="true"
          >
            <path
              fillRule="evenodd"
              d="M3 3a1 1 0 011-1h12a1 1 0 011 1v2.586a1 1 0 01-.293.707l-4.414 4.414A1 1 0 0112 11v5.382a1 1 0 01-.553.894l-2 1A1 1 0 018 17.382V11a1 1 0 01-.293-.707L3.293 5.879A1 1 0 013 5.172V3z"
              clipRule="evenodd"
            />
          </svg>
          <span className="hidden sm:inline">Filters</span>
          {enabledFields.size < ALL_SEARCH_FIELDS.length && (
            <span className="inline-flex items-center justify-center w-4 h-4 rounded-full bg-emerald-600 text-white text-[9px] font-bold leading-none">
              {enabledFields.size}
            </span>
          )}
        </button>

        {/* Search input — fills remaining width */}
        <div role="search" aria-label="Search studies and features" className="flex-1 min-w-0">
          <label htmlFor="studies-search-input" className="search-label">
            <input
              id="studies-search-input"
              type="search"
              value={inputValue}
              onChange={handleInputChange}
              placeholder="Search studies, genes, features…"
              autoComplete="off"
              spellCheck={false}
              aria-label="Search studies, genes, features"
              aria-describedby="search-hint"
              aria-busy={searchFetching}
            />

            {/* Search icon */}
            <svg
              className="search-icon"
              aria-hidden="true"
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M21 21l-4.35-4.35M17 11A6 6 0 1 1 5 11a6 6 0 0 1 12 0z"
              />
            </svg>

            {/* Slash visual badge — visible when input is empty */}
            {!searchFetching && !inputValue && (
              <span className="search-slash-icon" aria-hidden="true">
                /
              </span>
            )}

            {/* Clear button */}
            {inputValue && !searchFetching && (
              <button
                type="button"
                aria-label="Clear search"
                onClick={handleClear}
                className="search-clear-btn"
              >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  style={{ width: 14, height: 14 }}
                  viewBox="0 0 20 20"
                  fill="currentColor"
                  aria-hidden="true"
                >
                  <path
                    fillRule="evenodd"
                    d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                    clipRule="evenodd"
                  />
                </svg>
              </button>
            )}

            {/* Loading spinner */}
            {searchFetching && (
              <span className="search-spinner">
                <Spinner small />
              </span>
            )}
          </label>
          <p
            id="search-hint"
            className="mt-1 text-xs text-gray-400"
            aria-live="polite"
          >
            {inputValue.trim().length === 1
              ? 'Enter at least 2 characters to search.'
              : ''}
          </p>
        </div>
      </div>

      {/* ── Sidebar + Content layout ─────────────────────────────────────────── */}
      <div style={{ display: 'flex', gap: '1rem', alignItems: 'flex-start' }}>

        {/* ── Collapsible Filters sidebar ──────────────────────────────────── */}
        <FiltersSidebar
          open={sidebarOpen}
          enabledFields={enabledFields}
          onToggleField={toggleField}
        />

        {/* ── Main content / Results ───────────────────────────────────────── */}
        <div style={{ flex: 1, minWidth: 0 }}>
          {/* Results live region */}
          <div aria-live="polite" aria-atomic="false">
            {hasQuery && (
              <>
                {/* Error */}
                {searchError && (
                  <div
                    role="alert"
                    className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700"
                  >
                    Search failed. Please check your connection and try again.
                  </div>
                )}

                {/* Empty */}
                {searchSuccess && !searchFetching && allStudies.length === 0 && datasetMatches.length === 0 && (
                  <div
                    role="status"
                    className="rounded-lg border border-gray-200 bg-gray-50 p-6 text-center text-sm text-gray-500"
                  >
                    No studies found for &ldquo;{committedQuery}&rdquo;.
                    {enabledFields.size < ALL_SEARCH_FIELDS.length && (
                      <span className="block mt-1 text-xs text-gray-400">
                        Searching {enabledFields.size} of {ALL_SEARCH_FIELDS.length} fields — try enabling more fields in the Filters panel.
                      </span>
                    )}
                  </div>
                )}

                {/* Results */}
            {(allStudies.length > 0 || datasetMatches.length > 0) && (
              <div className="space-y-5">

                {/* ── Search summary header ──────────────────────────────── */}
                {matchSummary && (
                  <div className="rounded-lg border border-emerald-100 bg-emerald-50 px-4 py-3 flex flex-wrap gap-x-6 gap-y-1 text-xs text-emerald-800">
                    <span>
                      Query: <span className="font-semibold">&ldquo;{committedQuery}&rdquo;</span>
                    </span>
                    <span>
                      Studies: <span className="font-semibold">{matchSummary.total_studies}</span>
                    </span>
                    <span>
                      Datasets: <span className="font-semibold">{matchSummary.total_datasets}</span>
                    </span>
                    {matchSummary.total_dataset_matches > 0 && (
                      <span>
                        Dataset matches:{' '}
                        <span className="font-semibold">{matchSummary.total_dataset_matches}</span>
                      </span>
                    )}
                  </div>
                )}

                {/* Active cross-filter badge */}
                {activeFilter && (
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xs text-gray-500">Filtering by:</span>
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-600 text-white text-xs font-medium">
                      {activeFilter.label}: {activeFilter.value}
                      <button
                        type="button"
                        aria-label={`Remove filter: ${activeFilter.label} ${activeFilter.value}`}
                        onClick={clearFilter}
                        className="ml-0.5 hover:opacity-70 focus:outline-none"
                      >
                        ×
                      </button>
                    </span>
                    <span className="text-xs text-gray-400">
                      ({filteredStudies.length} of {allStudies.length} studies)
                    </span>
                  </div>
                )}

                {/* ── Matched Studies ──────────────────────────────────────── */}
                <section aria-labelledby="search-results-heading">
                  <h2
                    id="search-results-heading"
                    className="text-sm font-semibold text-gray-700 mb-2"
                  >
                    Studies{' '}
                    <span className="font-normal text-gray-400">
                      ({filteredStudies.length}
                      {!activeFilter && searchData?.next_cursor != null ? '+' : ''})
                    </span>
                  </h2>

                  {filteredStudies.length === 0 ? (
                    <p className="text-xs text-gray-400 py-4 text-center border border-dashed border-gray-200 rounded-lg">
                      No studies match this filter. Click the badge above to clear it.
                    </p>
                  ) : (
                    <>
                      <ul className="space-y-2" aria-label="Search results">
                        {visibleStudies.map((s) => (
                          <li key={s.id}>
                            <StudyResultCard
                              study={s}
                              activeFilter={activeFilter}
                              onTagClick={toggleFilter}
                              onResultClick={(id) =>
                                emitTelemetry('result_click', {
                                  studyId: id,
                                  query: committedQuery,
                                  rank: allStudies.findIndex((x) => x.id === id),
                                })
                              }
                            />
                          </li>
                        ))}
                      </ul>
                      {hasMore && (
                        <button
                          type="button"
                          onClick={() => setVisibleCount((n) => n + INITIAL_VISIBLE)}
                          className="mt-3 w-full py-2 text-xs text-emerald-600 border border-emerald-200 rounded-lg hover:bg-emerald-50 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
                        >
                          Show more ({filteredStudies.length - visibleCount} remaining)
                        </button>
                      )}
                    </>
                  )}
                </section>

                {/* ── Dataset matches (provenance) ────────────────────────── */}
                {datasetMatches.length > 0 && (
                  <section aria-labelledby="dataset-matches-heading">
                    <h2
                      id="dataset-matches-heading"
                      className="text-sm font-semibold text-gray-700 mb-2"
                    >
                      Dataset Matches{' '}
                      <span className="font-normal text-gray-400">
                        ({datasetMatches.length}
                        {(matchSummary?.total_dataset_matches ?? 0) > datasetMatches.length
                          ? '+'
                          : ''}
                        )
                      </span>
                    </h2>
                    <ul className="space-y-1.5">
                      {datasetMatches.slice(0, 12).map((dm, idx) => (
                        <li
                          key={`${dm.match_type}-${dm.dataset_id}-${idx}`}
                          className="flex flex-wrap items-start gap-2 px-3 py-2 bg-white rounded-lg border border-gray-200 text-xs"
                        >
                          <span
                            className={`shrink-0 px-1.5 py-0.5 rounded-full text-[10px] font-medium uppercase tracking-wide ${
                              dm.match_type === 'feature'
                                ? 'bg-indigo-100 text-indigo-700'
                                : dm.match_type === 'sample'
                                ? 'bg-amber-100 text-amber-700'
                                : 'bg-teal-100 text-teal-700'
                            }`}
                          >
                            {dm.match_type === 'feature'
                              ? 'feature'
                              : dm.match_type === 'sample'
                              ? 'sample'
                              : 'dataset'}
                          </span>
                          <span className="font-medium text-gray-800 truncate max-w-[200px]">
                            {dm.dataset_name}
                          </span>
                          {dm.modality && (
                            <span className="text-gray-400">({dm.modality})</span>
                          )}
                          {dm.matched_fields.map((mf, idx) => (
                            <span key={`${mf.field}-${idx}`} className="text-gray-500 italic truncate max-w-[240px]">
                              {mf.field}: &ldquo;{mf.snippet}&rdquo;
                            </span>
                          ))}
                        </li>
                      ))}
                    </ul>
                    {datasetMatches.length > 12 && (
                      <p className="mt-1 text-xs text-gray-400 text-center">
                        Showing 12 of {datasetMatches.length} dataset matches.
                      </p>
                    )}
                  </section>
                )}

                {/* ── Measurement + Matrix info ────────────────────────────── */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <InfoCard title="Measurement Info">
                    <KVRow label="Datasets in results" value={measurementSummary.totalDatasets} />
                    {Object.keys(measurementSummary.modalities).length > 0 ? (
                      <>
                        <div className="mt-2 pt-2 border-t border-gray-100">
                          <p className="text-xs font-medium text-gray-500 mb-1">By modality</p>
                          {Object.entries(measurementSummary.modalities).map(([mod, n]) => (
                            <KVRow
                              key={mod}
                              label={mod}
                              value={`${n} dataset${n === 1 ? '' : 's'}`}
                            />
                          ))}
                        </div>
                      </>
                    ) : (
                      <p className="text-xs text-gray-400 mt-1">No modality info available.</p>
                    )}
                    {measurementSummary.measurementTypes.length > 0 && (
                      <div className="mt-2 pt-2 border-t border-gray-100">
                        <p className="text-xs font-medium text-gray-500 mb-1">Measurement types</p>
                        {measurementSummary.measurementTypes.map((mt) => (
                          <KVRow key={mt.measurement_type} label={mt.measurement_type} value={mt.count} />
                        ))}
                      </div>
                    )}
                    {Object.keys(measurementSummary.organisms).length > 0 && (
                      <div className="mt-2 pt-2 border-t border-gray-100">
                        <p className="text-xs font-medium text-gray-500 mb-1">Organisms</p>
                        {Object.entries(measurementSummary.organisms).map(([org, n]) => (
                          <KVRow key={org} label={org} value={n} />
                        ))}
                      </div>
                    )}
                  </InfoCard>

                  <InfoCard title="Matrix Info">
                    <KVRow label="Studies matched" value={matrixSummary.totalStudies} />
                    <KVRow label="Datasets total" value={matrixSummary.totalDatasets} />
                    <KVRow label="With public accessions" value={matrixSummary.withAccessions} />
                    {matrixSummary.accessionSources !== '—' && (
                      <KVRow label="Repositories" value={matrixSummary.accessionSources} />
                    )}
                    {matrixSummary.modalitiesPresent !== '—' && (
                      <KVRow label="Modalities" value={matrixSummary.modalitiesPresent} />
                    )}
                    {(trajectoryData?.total_datasets ?? 0) > 0 && (
                      <KVRow
                        label={`Datasets with "${trajectoryData?.feature_name}"`}
                        value={trajectoryData?.total_datasets}
                      />
                    )}
                  </InfoCard>
                </div>

                {/* ── Visualizations ──────────────────────────────────────── */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">

                  {/* Chart 1: Modality distribution */}
                  <ChartCard
                    title="Modality Distribution"
                    subtitle="Click a bar or pill to filter the study list"
                    ariaLabel="Modality distribution: bar chart showing study count per modality, with keyboard-accessible filter pills below"
                  >
                    {modalityCounts.length > 0 ? (
                      <>
                        <ResponsiveContainer width="100%" height={180}>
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
                              tick={{ fontSize: 11, fill: '#374151' }}
                              axisLine={false}
                              tickLine={false}
                            />
                            <YAxis
                              allowDecimals={false}
                              tick={{ fontSize: 11, fill: '#374151' }}
                              axisLine={false}
                              tickLine={false}
                            />
                            <Tooltip
                              contentStyle={CHART_TOOLTIP_STYLE}
                              cursor={{ fill: '#f0fdf4' }}
                            />
                            <Bar
                              dataKey="count"
                              radius={[4, 4, 0, 0]}
                              maxBarSize={48}
                              style={{ cursor: 'pointer' }}
                              onClick={(bar) =>
                                toggleFilter({ key: 'modality', value: String(bar.payload?.name), label: 'Modality' })
                              }
                            >
                              {modalityCounts.map((entry) => (
                                <Cell
                                  key={entry.name}
                                  fill={
                                    activeFilter?.key === 'modality' &&
                                    activeFilter.value === entry.name
                                      ? '#059669'
                                      : '#10b981'
                                  }
                                />
                              ))}
                            </Bar>
                          </BarChart>
                        </ResponsiveContainer>
                        <AccessibleFilterPills
                          facetKey="modality"
                          facetLabel="Modality"
                          entries={modalityCounts}
                          activeFilter={activeFilter}
                          onToggle={toggleFilter}
                        />
                      </>
                    ) : (
                      <p className="text-xs text-gray-400 py-8 text-center">
                        No modality data in these results.
                      </p>
                    )}
                  </ChartCard>

                  {/* Chart 2: Trajectory line chart (feature found), Tissue Distribution, or ontology bar chart */}
                  {trajectoryChartSeries != null ? (
                    <ChartCard
                      title={`Expression Trajectory: ${trajectoryData?.feature_name ?? 'Feature'}`}
                      subtitle="Control-normalized expression across datasets"
                      ariaLabel={`Line chart: control-normalized expression for ${trajectoryData?.feature_name ?? 'searched feature'} across studies and datasets`}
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
                            tick={{ fontSize: 10, fill: '#374151' }}
                            axisLine={false}
                            tickLine={false}
                          />
                          <YAxis
                            tick={{ fontSize: 11, fill: '#374151' }}
                            axisLine={false}
                            tickLine={false}
                          />
                          <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                          <Legend iconSize={8} wrapperStyle={{ fontSize: 10 }} />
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
                  ) : tissueCounts.length > 0 ? (
                    <ChartCard
                      title="Tissue Distribution"
                      subtitle="Studies by tissue — click a bar or pill to filter"
                      ariaLabel="Tissue distribution: bar chart showing study count per tissue, with keyboard-accessible filter pills below"
                    >
                      {trajectoryFetching && (
                        <div className="flex items-center justify-center py-8">
                          <Spinner />
                        </div>
                      )}
                      {!trajectoryFetching && trajectoryIsError && (
                        <p
                          role="note"
                          className="text-xs text-amber-600 bg-amber-50 border border-amber-200 rounded-md px-3 py-2 mb-3"
                        >
                          {trajectoryError?.message ?? 'Could not load feature trajectory.'}
                        </p>
                      )}
                      {!trajectoryFetching && (
                        <>
                          <ResponsiveContainer width="100%" height={180}>
                            <BarChart
                              data={tissueCounts}
                              margin={{ top: 4, right: 8, left: -20, bottom: 4 }}
                            >
                              <CartesianGrid
                                strokeDasharray="3 3"
                                stroke="#e5e7eb"
                                vertical={false}
                              />
                              <XAxis
                                dataKey="name"
                                tick={{ fontSize: 10, fill: '#374151' }}
                                axisLine={false}
                                tickLine={false}
                              />
                              <YAxis
                                allowDecimals={false}
                                tick={{ fontSize: 11, fill: '#374151' }}
                                axisLine={false}
                                tickLine={false}
                              />
                              <Tooltip
                                contentStyle={CHART_TOOLTIP_STYLE}
                                cursor={{ fill: '#eef2ff' }}
                              />
                              <Bar
                                dataKey="count"
                                radius={[4, 4, 0, 0]}
                                maxBarSize={48}
                                style={{ cursor: 'pointer' }}
                                onClick={(bar) =>
                                  toggleFilter({ key: 'tissue', value: String(bar.payload?.name), label: 'Tissue' })
                                }
                              >
                                {tissueCounts.map((entry) => (
                                  <Cell
                                    key={entry.name}
                                    fill={
                                      activeFilter?.key === 'tissue' &&
                                      activeFilter.value === entry.name
                                        ? '#4f46e5'
                                        : '#6366f1'
                                    }
                                  />
                                ))}
                              </Bar>
                            </BarChart>
                          </ResponsiveContainer>
                          <AccessibleFilterPills
                            facetKey="tissue"
                            facetLabel="Tissue"
                            entries={tissueCounts}
                            activeFilter={activeFilter}
                            onToggle={toggleFilter}
                          />
                        </>
                      )}
                    </ChartCard>
                  ) : (
                    <ChartCard
                      title={`${secondFacet.label} Distribution`}
                      subtitle={`Studies by ${secondFacet.label.toLowerCase()} — click a bar or pill to filter`}
                      ariaLabel={`${secondFacet.label} distribution: bar chart with keyboard-accessible filter pills`}
                    >
                      {/* Loading spinner */}
                      {trajectoryFetching && (
                        <div className="flex items-center justify-center py-8">
                          <Spinner />
                        </div>
                      )}

                      {/* 400-error hint (e.g., multiple measurement types — user action needed) */}
                      {!trajectoryFetching && trajectoryIsError && (
                        <p
                          role="note"
                          className="text-xs text-amber-600 bg-amber-50 border border-amber-200 rounded-md px-3 py-2 mb-3"
                        >
                          {trajectoryError?.message ?? 'Could not load feature trajectory.'}
                        </p>
                      )}

                      {/* Ontology distribution chart (shown when trajectory is unavailable/errored) */}
                      {!trajectoryFetching && (secondChartEntries.length > 0 ? (
                        <>
                          <ResponsiveContainer width="100%" height={180}>
                            <BarChart
                              data={secondChartEntries}
                              margin={{ top: 4, right: 8, left: -20, bottom: 4 }}
                            >
                              <CartesianGrid
                                strokeDasharray="3 3"
                                stroke="#e5e7eb"
                                vertical={false}
                              />
                              <XAxis
                                dataKey="name"
                                tick={{ fontSize: 10, fill: '#374151' }}
                                axisLine={false}
                                tickLine={false}
                              />
                              <YAxis
                                allowDecimals={false}
                                tick={{ fontSize: 11, fill: '#374151' }}
                                axisLine={false}
                                tickLine={false}
                              />
                              <Tooltip
                                contentStyle={CHART_TOOLTIP_STYLE}
                                cursor={{ fill: '#eef2ff' }}
                              />
                              <Bar
                                dataKey="count"
                                radius={[4, 4, 0, 0]}
                                maxBarSize={48}
                                style={{ cursor: 'pointer' }}
                                onClick={(bar) =>
                                  toggleFilter({
                                    key: secondFacet.key,
                                    value: String(bar.payload?.name),
                                    label: secondFacet.label,
                                  })
                                }
                              >
                                {secondChartEntries.map((entry) => (
                                  <Cell
                                    key={entry.name}
                                    fill={
                                      activeFilter?.key === secondFacet.key &&
                                      activeFilter.value === entry.name
                                        ? '#4f46e5'
                                        : '#6366f1'
                                    }
                                  />
                                ))}
                              </Bar>
                            </BarChart>
                          </ResponsiveContainer>
                          <AccessibleFilterPills
                            facetKey={secondFacet.key}
                            facetLabel={secondFacet.label}
                            entries={secondChartEntries}
                            activeFilter={activeFilter}
                            onToggle={toggleFilter}
                          />
                        </>
                      ) : (
                        !trajectoryIsError && (
                          <p className="text-xs text-gray-400 py-8 text-center">
                            No {secondFacet.label.toLowerCase()} data in these results.
                          </p>
                        )
                      ))}
                    </ChartCard>
                  )}
                </div>
              </div>
            )}
          </>
        )}
      </div>
      </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Public export — wraps inner component in Suspense (required for useSearchParams)
// ---------------------------------------------------------------------------

export default function StudiesSearchPanel() {
  return (
    <Suspense
      fallback={
        <label className="search-label" aria-label="Search studies, genes, features">
          <input
            type="search"
            disabled
            placeholder="Search studies, genes, features…"
            aria-label="Search studies, genes, features"
            className="search-disabled"
          />
          <span className="search-slash-icon" aria-hidden="true">
            /
          </span>
        </label>
      }
    >
      <StudiesSearchPanelInner />
    </Suspense>
  );
}
