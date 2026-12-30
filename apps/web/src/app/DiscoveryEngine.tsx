'use client';

import { useState, useEffect, useRef, useCallback } from 'react';
import { useQuery, keepPreviousData } from '@tanstack/react-query';
import Link from 'next/link';

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface StudySummary {
  id: number;
  name: string;
  description?: string | null;
  ontology?: Record<string, unknown> | null;
  accessions?: Record<string, unknown> | null;
  created_at?: string | null;
}

interface AutocompleteResult {
  features: string[];
  ontology_terms: { key: string; value: string }[];
}

interface SearchResponse {
  data: StudySummary[];
  next_cursor: number | null;
}

interface Filters {
  organism: string;
  modality: string;
  disease: string;
}

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const MODALITIES = [
  { value: '', label: 'All modalities' },
  { value: 'time_series', label: 'Time-Series' },
  { value: 'rna_seq', label: 'RNA-Seq' },
];

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function buildSearchUrl(q: string, filters: Filters): string {
  const params = new URLSearchParams();
  if (q.trim()) params.set('q', q.trim());
  if (filters.organism) params.set('organism_name', filters.organism);
  if (filters.modality) params.set('modality', filters.modality);
  if (filters.disease) params.set('disease', filters.disease);
  params.set('limit', '50');
  const qs = params.toString();
  return `/api/search${qs ? `?${qs}` : ''}`;
}

function buildAutocompleteUrl(q: string): string {
  return `/api/search/autocomplete?q=${encodeURIComponent(q)}&limit=8`;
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

function StudyCard({ study }: { study: StudySummary }) {
  const ont = study.ontology ?? {};
  return (
    <Link
      href={`/studies/${study.id}`}
      className="block p-4 bg-white rounded-lg border border-gray-200 shadow-sm hover:shadow-md hover:border-emerald-300 transition-all"
    >
      <h3 className="font-semibold text-gray-900 mb-1 leading-tight">{study.name}</h3>
      {study.description && (
        <p className="text-sm text-gray-500 mb-2 line-clamp-2">{study.description}</p>
      )}
      <div className="flex flex-wrap gap-1.5 mt-2">
        {ont.organism_name != null && (
          <OntologyTag label="Organism" value={ont.organism_name} />
        )}
        {ont.disease != null && <OntologyTag label="Disease" value={ont.disease} />}
        {ont.tissue != null && <OntologyTag label="Tissue" value={ont.tissue} />}
        {ont.modality != null && <OntologyTag label="Modality" value={ont.modality} />}
      </div>
    </Link>
  );
}

function FacetedSidebar({
  filters,
  onChange,
}: {
  filters: Filters;
  onChange: (updated: Partial<Filters>) => void;
}) {
  return (
    <div className="space-y-6">
      <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wide">
        Filters
      </h2>

      {/* Modality */}
      <div>
        <label className="block text-xs font-medium text-gray-600 mb-1.5">
          Modality
        </label>
        <div className="space-y-1">
          {MODALITIES.map((m) => (
            <label key={m.value} className="flex items-center gap-2 cursor-pointer group">
              <input
                type="radio"
                name="modality"
                value={m.value}
                checked={filters.modality === m.value}
                onChange={() => onChange({ modality: m.value })}
                className="accent-emerald-600"
              />
              <span className="text-sm text-gray-700 group-hover:text-emerald-700">
                {m.label}
              </span>
            </label>
          ))}
        </div>
      </div>

      {/* Organism */}
      <div>
        <label className="block text-xs font-medium text-gray-600 mb-1.5" htmlFor="organism-filter">
          Organism
        </label>
        <input
          id="organism-filter"
          type="text"
          placeholder="e.g. Homo sapiens"
          value={filters.organism}
          onChange={(e) => onChange({ organism: e.target.value })}
          className="w-full text-sm border border-gray-300 rounded-md px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-emerald-400"
        />
      </div>

      {/* Disease */}
      <div>
        <label className="block text-xs font-medium text-gray-600 mb-1.5" htmlFor="disease-filter">
          Disease
        </label>
        <input
          id="disease-filter"
          type="text"
          placeholder="e.g. cancer"
          value={filters.disease}
          onChange={(e) => onChange({ disease: e.target.value })}
          className="w-full text-sm border border-gray-300 rounded-md px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-emerald-400"
        />
      </div>

      {/* Reset */}
      {(filters.modality || filters.organism || filters.disease) && (
        <button
          onClick={() => onChange({ modality: '', organism: '', disease: '' })}
          className="w-full text-xs text-gray-500 hover:text-red-600 underline text-left"
        >
          Clear all filters
        </button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

export default function DiscoveryEngine() {
  const [rawQuery, setRawQuery] = useState('');
  const [committedQuery, setCommittedQuery] = useState('');
  const [filters, setFilters] = useState<Filters>({ organism: '', modality: '', disease: '' });
  const [showSuggestions, setShowSuggestions] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // Debounce search query by 300 ms so we don't fire on every keystroke.
  useEffect(() => {
    const t = setTimeout(() => setCommittedQuery(rawQuery), 300);
    return () => clearTimeout(t);
  }, [rawQuery]);

  // ---------------------------------------------------------------------------
  // Autocomplete query (fires while typing, min 2 chars)
  // ---------------------------------------------------------------------------
  const { data: acData } = useQuery<AutocompleteResult>({
    queryKey: ['autocomplete', rawQuery],
    queryFn: () => fetch(buildAutocompleteUrl(rawQuery)).then((r) => r.json()),
    enabled: rawQuery.trim().length >= 2,
    staleTime: 30_000,
  });

  const suggestions: string[] = [
    ...(acData?.features ?? []),
    ...(acData?.ontology_terms?.map((t) => t.value) ?? []),
  ].slice(0, 8);

  // ---------------------------------------------------------------------------
  // Main search query (fires on committed query + filter changes)
  // ---------------------------------------------------------------------------
  const searchUrl = buildSearchUrl(committedQuery, filters);
  const shouldSearch = Boolean(committedQuery.trim().length > 0 || filters.modality || filters.organism || filters.disease);

  const { data: searchData, isFetching, isError } = useQuery<SearchResponse>({
    queryKey: ['discovery-search', committedQuery, filters],
    queryFn: () => fetch(searchUrl).then((r) => r.json()),
    enabled: shouldSearch,
    staleTime: 30_000,
    placeholderData: keepPreviousData,
  });

  const results = searchData?.data ?? [];

  // Close suggestions when clicking outside
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setShowSuggestions(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleSuggestionClick = useCallback((suggestion: string) => {
    setRawQuery(suggestion);
    setShowSuggestions(false);
    inputRef.current?.focus();
  }, []);

  const handleFilterChange = useCallback((updated: Partial<Filters>) => {
    setFilters((prev) => ({ ...prev, ...updated }));
  }, []);

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------

  return (
    <div className="flex min-h-screen bg-gray-50">
      {/* Faceted Sidebar */}
      <aside className="w-60 shrink-0 bg-white shadow-sm border-r border-gray-200 p-5">
        <FacetedSidebar filters={filters} onChange={handleFilterChange} />
      </aside>

      {/* Main Content */}
      <main className="flex-1 p-8 space-y-6 overflow-auto">
        {/* Hero / Title */}
        <div className="text-center mb-2">
          <h1 className="text-3xl font-bold text-gray-900 tracking-tight">
            Discovery Engine
          </h1>
          <p className="mt-2 text-gray-500 text-sm max-w-xl mx-auto">
            Search genes, proteins, and ontology terms across all platform datasets.
            Use the sidebar to filter by modality, organism, or disease.
          </p>
        </div>

        {/* Search Bar */}
        <div ref={containerRef} className="relative max-w-2xl mx-auto">
          <div className="flex items-center border border-gray-300 rounded-xl bg-white shadow-sm focus-within:ring-2 focus-within:ring-emerald-400 focus-within:border-emerald-400">
            <span className="pl-4 text-gray-400">
              {/* Magnifier icon */}
              <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35M17 11A6 6 0 1 1 5 11a6 6 0 0 1 12 0z" />
              </svg>
            </span>
            <input
              ref={inputRef}
              type="text"
              value={rawQuery}
              onChange={(e) => {
                setRawQuery(e.target.value);
                setShowSuggestions(true);
              }}
              onFocus={() => rawQuery.length >= 2 && setShowSuggestions(true)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') setShowSuggestions(false);
                if (e.key === 'Enter') setShowSuggestions(false);
              }}
              placeholder="Search genes, proteins, studies…"
              className="flex-1 px-3 py-3 bg-transparent text-sm text-gray-800 placeholder-gray-400 focus:outline-none"
              aria-label="Discovery search"
              aria-autocomplete="list"
              aria-expanded={showSuggestions && suggestions.length > 0}
            />
            {rawQuery && (
              <button
                onClick={() => { setRawQuery(''); setShowSuggestions(false); }}
                className="pr-4 text-gray-400 hover:text-gray-600"
                aria-label="Clear search"
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            )}
          </div>

          {/* Autocomplete dropdown */}
          {showSuggestions && suggestions.length > 0 && (
            <ul
              role="listbox"
              className="absolute z-20 mt-1 w-full bg-white border border-gray-200 rounded-lg shadow-lg overflow-hidden"
            >
              {suggestions.map((s, i) => (
                <li key={`${i}-${s}`}>
                  <button
                    onMouseDown={(e) => { e.preventDefault(); handleSuggestionClick(s); }}
                    className="w-full text-left px-4 py-2 text-sm text-gray-800 hover:bg-emerald-50 hover:text-emerald-700 flex items-center gap-2"
                    role="option"
                  >
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-3.5 w-3.5 text-gray-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35M17 11A6 6 0 1 1 5 11a6 6 0 0 1 12 0z" />
                    </svg>
                    {s}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Results area */}
        <div className="max-w-2xl mx-auto">
          {/* Loading indicator */}
          {isFetching && (
            <p className="text-center text-sm text-gray-400 py-4 animate-pulse">
              Searching…
            </p>
          )}

          {/* Error */}
          {isError && (
            <p className="text-center text-sm text-red-500 py-4">
              Search failed. Please try again.
            </p>
          )}

          {/* Results */}
          {!isFetching && results.length > 0 && (
            <>
              <p className="text-xs text-gray-400 mb-3">
                {results.length} {results.length === 1 ? 'result' : 'results'}
                {searchData?.next_cursor != null ? '+' : ''}
              </p>
              <div className="space-y-3">
                {results.map((study) => (
                  <StudyCard key={study.id} study={study} />
                ))}
              </div>
            </>
          )}

          {/* Empty state */}
          {!isFetching && !isError && shouldSearch && results.length === 0 && (
            <div className="text-center py-16 text-gray-400">
              <svg xmlns="http://www.w3.org/2000/svg" className="h-12 w-12 mx-auto mb-3 opacity-40" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9.172 16.172a4 4 0 015.656 0M9 10h.01M15 10h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <p className="text-sm">No studies found matching your query.</p>
            </div>
          )}

          {/* Default (no query, no filters) */}
          {!shouldSearch && (
            <div className="text-center py-16 text-gray-300">
              <svg xmlns="http://www.w3.org/2000/svg" className="h-16 w-16 mx-auto mb-4 opacity-50" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35M17 11A6 6 0 1 1 5 11a6 6 0 0 1 12 0z" />
              </svg>
              <p className="text-base font-medium text-gray-400">Start typing to discover studies</p>
              <p className="text-sm text-gray-300 mt-1">
                Or use the filters on the left to browse by modality, organism, or disease.
              </p>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
