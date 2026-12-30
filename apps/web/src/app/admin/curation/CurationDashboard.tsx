'use client';

import { useState, Fragment } from 'react';
import Link from 'next/link';
import {
  createExpandedRowModel,
  flexRender,
  rowExpandingFeature,
  tableFeatures,
  useTable,
  type ColumnDef,
  type ExpandedState,
} from '@tanstack/react-table';

/** Table features of the curation table: the core and expandable rows. */
const curationFeatures = tableFeatures({
  rowExpandingFeature,
  expandedRowModel: createExpandedRowModel(),
});
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import type { DatasetCurationInfo, StudyCurationRow } from './page';

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/** Expected ontology keys used for completeness scoring (mirrors backend). */
const ONTOLOGY_KEYS = ['ncbi_taxon_id', 'disease', 'tissue', 'cell_type'] as const;

function computeCompleteness(ontology: Record<string, unknown> | null): number {
  if (!ontology) return 0;
  const present = ONTOLOGY_KEYS.filter((k) => ontology[k] != null).length;
  return Math.round((present / ONTOLOGY_KEYS.length) * 100) / 100;
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function QcStatusBadge({ status }: { status: string | null }) {
  if (!status) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-gray-100 text-gray-600">
        Pending
      </span>
    );
  }
  const lower = status.toLowerCase();
  if (lower === 'ok' || lower === 'pass') {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-green-100 text-green-700">
        ✓ {status}
      </span>
    );
  }
  if (lower === 'warning' || lower === 'warn') {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-yellow-100 text-yellow-700">
        ⚠ {status}
      </span>
    );
  }
  if (lower === 'error' || lower === 'fail') {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-red-100 text-red-700">
        ✗ {status}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-blue-100 text-blue-700">
      {status}
    </span>
  );
}

function CompletenessBar({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const color =
    pct >= 75
      ? 'bg-emerald-500'
      : pct >= 50
        ? 'bg-yellow-400'
        : pct > 0
          ? 'bg-orange-400'
          : 'bg-gray-200';
  return (
    <div className="flex items-center gap-2">
      <div className="w-24 h-2 rounded-full bg-gray-200 overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs text-gray-600">{pct}%</span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Ontology Editor
// ---------------------------------------------------------------------------

interface OntologyEditorProps {
  studyId: number;
  initial: Record<string, unknown> | null;
  isSaving: boolean;
  onSave: (ontology: Record<string, unknown>) => void;
  onCancel: () => void;
}

function OntologyEditor({
  studyId,
  initial,
  isSaving,
  onSave,
  onCancel,
}: OntologyEditorProps) {
  const [fields, setFields] = useState<Record<string, string>>(() => {
    const base: Record<string, string> = {};
    ONTOLOGY_KEYS.forEach((k) => {
      base[k] = initial?.[k] != null ? String(initial[k]) : '';
    });
    // preserve any extra keys from existing ontology
    if (initial) {
      Object.entries(initial).forEach(([k, v]) => {
        if (!ONTOLOGY_KEYS.includes(k as (typeof ONTOLOGY_KEYS)[number])) {
          base[k] = v != null ? String(v) : '';
        }
      });
    }
    return base;
  });

  const [extraKey, setExtraKey] = useState('');
  const [jsonError, setJsonError] = useState<string | null>(null);

  function handleChange(key: string, val: string) {
    setJsonError(null);
    setFields((prev) => ({ ...prev, [key]: val }));
  }

  function addExtraKey() {
    const k = extraKey.trim();
    if (!k) {
      setJsonError('Key name cannot be empty.');
      return;
    }
    if (k in fields) {
      setJsonError(`Key "${k}" already exists.`);
      return;
    }
    setFields((prev) => ({ ...prev, [k]: '' }));
    setExtraKey('');
    setJsonError(null);
  }

  function removeKey(key: string) {
    setFields((prev) => {
      const next = { ...prev };
      delete next[key];
      return next;
    });
  }

  function handleSave() {
    setJsonError(null);
    const result: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(fields)) {
      if (v === '') continue;
      if (k === 'ncbi_taxon_id') {
        const num = Number(v);
        result[k] = !isNaN(num) ? num : v;
      } else {
        result[k] = v;
      }
    }
    onSave(result);
  }

  const knownKeys = ONTOLOGY_KEYS as readonly string[];
  const extraKeys = Object.keys(fields).filter((k) => !knownKeys.includes(k));

  return (
    <div className="mt-2 bg-gray-50 border border-gray-200 rounded-lg p-4 space-y-3">
      <h3 className="text-sm font-semibold text-gray-700">
        Edit Ontology Tags — Study #{studyId}
      </h3>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {ONTOLOGY_KEYS.map((key) => (
          <div key={key}>
            <label className="block text-xs font-medium text-gray-500 mb-1 uppercase tracking-wide">
              {key}
            </label>
            <input
              type="text"
              value={fields[key] ?? ''}
              onChange={(e) => handleChange(key, e.target.value)}
              placeholder={key === 'ncbi_taxon_id' ? '9606' : `e.g. MONDO:0005148`}
              className="w-full border border-gray-300 rounded px-2 py-1 text-sm focus:outline-none focus:ring-1 focus:ring-emerald-400"
            />
          </div>
        ))}
        {extraKeys.map((key) => (
          <div key={key} className="relative">
            <label className="block text-xs font-medium text-gray-500 mb-1 uppercase tracking-wide">
              {key}
            </label>
            <div className="flex gap-1">
              <input
                type="text"
                value={fields[key] ?? ''}
                onChange={(e) => handleChange(key, e.target.value)}
                className="flex-1 border border-gray-300 rounded px-2 py-1 text-sm focus:outline-none focus:ring-1 focus:ring-emerald-400"
              />
              <button
                type="button"
                onClick={() => removeKey(key)}
                className="text-xs text-red-500 hover:text-red-700 px-1"
                title="Remove field"
              >
                ✕
              </button>
            </div>
          </div>
        ))}
      </div>

      {/* Add custom key */}
      <div className="flex gap-2 items-center">
        <input
          type="text"
          value={extraKey}
          onChange={(e) => setExtraKey(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && addExtraKey()}
          placeholder="Add custom key…"
          className="border border-dashed border-gray-300 rounded px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-emerald-400 w-40"
        />
        <button
          type="button"
          onClick={addExtraKey}
          className="text-xs text-emerald-600 hover:text-emerald-800 font-medium"
        >
          + Add
        </button>
      </div>

      {jsonError && (
        <p className="text-xs text-red-500">{jsonError}</p>
      )}

      <div className="flex gap-2">
        <button
          type="button"
          onClick={handleSave}
          disabled={isSaving}
          className="px-3 py-1.5 text-sm font-medium bg-emerald-600 text-white rounded hover:bg-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {isSaving ? 'Saving…' : 'Save Ontology'}
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={isSaving}
          className="px-3 py-1.5 text-sm font-medium text-gray-600 bg-white border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Dataset sub-table (rendered inside expanded rows)
// ---------------------------------------------------------------------------

interface DatasetSubTableProps {
  studyId: number;
  datasets: DatasetCurationInfo[];
  archivingId: number | null;
  onNewVersion: (datasetId: number) => void;
}

function DatasetSubTable({
  studyId,
  datasets,
  archivingId,
  onNewVersion,
}: DatasetSubTableProps) {
  if (datasets.length === 0) {
    return (
      <p className="text-xs text-gray-400 italic py-2">
        No datasets for this study.
      </p>
    );
  }

  return (
    <table className="min-w-full text-xs border-collapse">
      <thead>
        <tr className="bg-gray-100 text-gray-500 uppercase tracking-wider">
          <th className="px-3 py-1.5 text-left font-medium">Dataset</th>
          <th className="px-3 py-1.5 text-left font-medium">Modality</th>
          <th className="px-3 py-1.5 text-left font-medium">Version</th>
          <th className="px-3 py-1.5 text-left font-medium">QC Status</th>
          <th className="px-3 py-1.5 text-left font-medium">QC Metrics</th>
          <th className="px-3 py-1.5 text-left font-medium">Action</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-gray-100">
        {datasets.map((ds) => (
          <tr key={ds.id} className={ds.is_archived ? 'opacity-50' : ''}>
            <td className="px-3 py-2">
              <Link
                href={`/datasets/${ds.id}`}
                className="text-emerald-600 hover:underline"
              >
                {ds.name}
              </Link>
            </td>
            <td className="px-3 py-2 text-gray-600">{ds.modality}</td>
            <td className="px-3 py-2">
              <span
                className={`font-mono ${ds.is_archived ? 'text-gray-400 line-through' : 'text-gray-700'}`}
              >
                {ds.version_tag}
              </span>
              {ds.is_archived && (
                <span className="ml-1 text-gray-400 italic">(archived)</span>
              )}
            </td>
            <td className="px-3 py-2">
              <QcStatusBadge status={ds.status} />
            </td>
            <td className="px-3 py-2 max-w-xs truncate text-gray-500">
              {ds.dataset_qc_metrics
                ? Object.entries(ds.dataset_qc_metrics)
                    .slice(0, 3)
                    .map(([k, v]) => `${k}: ${v}`)
                    .join(' · ')
                : '—'}
            </td>
            <td className="px-3 py-2">
              {!ds.is_archived ? (
                <button
                  type="button"
                  disabled={archivingId === ds.id}
                  onClick={() => onNewVersion(ds.id)}
                  className="px-2 py-1 text-xs font-medium text-white bg-amber-500 rounded hover:bg-amber-600 disabled:opacity-50 disabled:cursor-not-allowed"
                  title="Archive current version and create a new one"
                >
                  {archivingId === ds.id ? 'Creating…' : 'Archive → New Version'}
                </button>
              ) : (
                <span className="text-gray-400 italic">Archived</span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------------------
// Main dashboard
// ---------------------------------------------------------------------------

export default function CurationDashboard({
  initialData,
}: {
  initialData: StudyCurationRow[];
}) {
  const queryClient = useQueryClient();
  const [expanded, setExpanded] = useState<ExpandedState>({});
  const [editingStudyId, setEditingStudyId] = useState<number | null>(null);

  // React Query – keeps data fresh; seeded with SSR initial data
  const { data: rows = initialData, error } = useQuery<StudyCurationRow[]>({
    queryKey: ['admin-curation'],
    queryFn: async () => {
      const res = await fetch('/api/admin/curation');
      if (!res.ok) throw new Error('Failed to fetch curation data');
      const body = await res.json();
      return body.data as StudyCurationRow[];
    },
    initialData,
    staleTime: 30_000,
  });

  // Ontology PATCH mutation with optimistic update
  const ontologyMutation = useMutation<
    { id: number; ontology: Record<string, unknown> | null; ontology_completeness: number },
    Error,
    { studyId: number; ontology: Record<string, unknown> },
    { prev: StudyCurationRow[] }
  >({
    mutationFn: async ({ studyId, ontology }) => {
      const res = await fetch(`/api/admin/studies/${studyId}/ontology`, {
        method: 'PATCH',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ ontology }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: 'Unknown error' }));
        throw new Error(err.detail ?? 'Failed to update ontology');
      }
      return res.json();
    },
    onMutate: async ({ studyId, ontology }) => {
      // Cancel in-flight refetches so they don't overwrite the optimistic update
      await queryClient.cancelQueries({ queryKey: ['admin-curation'] });
      const prev = queryClient.getQueryData<StudyCurationRow[]>(['admin-curation']) ?? initialData;
      // Apply optimistic update
      queryClient.setQueryData<StudyCurationRow[]>(['admin-curation'], (old = []) =>
        old.map((row) =>
          row.id === studyId
            ? { ...row, ontology, ontology_completeness: computeCompleteness(ontology) }
            : row,
        ),
      );
      setEditingStudyId(null);
      return { prev };
    },
    onError: (_err, _vars, context) => {
      // Roll back on failure
      if (context?.prev) {
        queryClient.setQueryData(['admin-curation'], context.prev);
      }
      setEditingStudyId(_vars.studyId);
    },
    onSuccess: (data, { studyId }) => {
      queryClient.setQueryData<StudyCurationRow[]>(['admin-curation'], (old = []) =>
        old.map((row) =>
          row.id === studyId
            ? {
                ...row,
                ontology: data.ontology,
                ontology_completeness: data.ontology_completeness,
              }
            : row,
        ),
      );
    },
  });

  // Archive → New Version mutation with optimistic update
  const versionMutation = useMutation<
    Record<string, unknown>,
    Error,
    number,
    { prev: StudyCurationRow[] }
  >({
    mutationFn: async (datasetId) => {
      const res = await fetch(`/api/admin/datasets/${datasetId}/new-version`, {
        method: 'POST',
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: 'Unknown error' }));
        throw new Error(err.detail ?? 'Failed to create new version');
      }
      return res.json();
    },
    onMutate: async (datasetId) => {
      await queryClient.cancelQueries({ queryKey: ['admin-curation'] });
      const prev = queryClient.getQueryData<StudyCurationRow[]>(['admin-curation']) ?? initialData;
      // Optimistic: mark the target dataset as archived
      queryClient.setQueryData<StudyCurationRow[]>(['admin-curation'], (old = []) =>
        old.map((row) => ({
          ...row,
          datasets: row.datasets.map((ds) =>
            ds.id === datasetId ? { ...ds, is_archived: true } : ds,
          ),
        })),
      );
      return { prev };
    },
    onError: (_err, _id, context) => {
      if (context?.prev) {
        queryClient.setQueryData(['admin-curation'], context.prev);
      }
    },
    onSettled: () => {
      // Always re-fetch so the new version row appears
      queryClient.invalidateQueries({ queryKey: ['admin-curation'] });
    },
  });

  // TanStack Table columns
  const columns: ColumnDef<typeof curationFeatures, StudyCurationRow>[] = [
    {
      id: 'expander',
      header: () => null,
      cell: ({ row }) => (
        <button
          type="button"
          onClick={row.getToggleExpandedHandler()}
          className="text-gray-400 hover:text-gray-700 text-base w-5"
          aria-label={row.getIsExpanded() ? 'Collapse' : 'Expand'}
        >
          {row.getIsExpanded() ? '▾' : '▸'}
        </button>
      ),
    },
    {
      accessorKey: 'name',
      header: 'Study',
      cell: ({ row }) => (
        <div>
          <Link
            href={`/studies/${row.original.id}`}
            className="text-emerald-600 hover:underline font-medium"
          >
            {row.original.name}
          </Link>
          {row.original.description && (
            <p className="text-xs text-gray-400 mt-0.5 truncate max-w-xs">
              {row.original.description}
            </p>
          )}
        </div>
      ),
    },
    {
      id: 'datasets_count',
      header: 'Datasets',
      cell: ({ row }) => {
        const active = row.original.datasets.filter((d) => !d.is_archived);
        const archived = row.original.datasets.filter((d) => d.is_archived);
        return (
          <span className="text-sm text-gray-700">
            {active.length} active
            {archived.length > 0 && (
              <span className="ml-1 text-gray-400 text-xs">
                (+{archived.length} archived)
              </span>
            )}
          </span>
        );
      },
    },
    {
      id: 'qc_status',
      header: 'QC Status',
      cell: ({ row }) => {
        const active = row.original.datasets.filter((d) => !d.is_archived);
        if (active.length === 0) {
          return <span className="text-xs text-gray-400 italic">No data</span>;
        }
        return (
          <div className="flex flex-col gap-0.5">
            {active.map((ds) => (
              <QcStatusBadge key={ds.id} status={ds.status} />
            ))}
          </div>
        );
      },
    },
    {
      accessorKey: 'ontology_completeness',
      header: 'Ontology Completeness',
      cell: ({ row }) => (
        <CompletenessBar value={row.original.ontology_completeness} />
      ),
    },
    {
      id: 'actions',
      header: 'Actions',
      cell: ({ row }) => (
        <button
          type="button"
          onClick={() =>
            setEditingStudyId(
              editingStudyId === row.original.id ? null : row.original.id,
            )
          }
          className={`px-2.5 py-1 text-xs font-medium rounded border transition-colors ${
            editingStudyId === row.original.id
              ? 'bg-gray-100 border-gray-300 text-gray-600'
              : 'bg-white border-emerald-300 text-emerald-700 hover:bg-emerald-50'
          }`}
        >
          {editingStudyId === row.original.id ? 'Close Editor' : 'Edit Ontology'}
        </button>
      ),
    },
  ];

  const table = useTable({
    features: curationFeatures,
    data: rows,
    columns,
    state: { expanded },
    onExpandedChange: setExpanded,
    getRowCanExpand: () => true,
    getRowId: (row) => String(row.id),
  });

  if (error) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-600">
        Failed to load curation data. Please refresh.
      </div>
    );
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-gray-200 shadow-sm">
      <table className="min-w-full divide-y divide-gray-200">
        <thead className="bg-gray-50">
          {table.getHeaderGroups().map((hg) => (
            <tr key={hg.id}>
              {hg.headers.map((h) => (
                <th
                  key={h.id}
                  className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider"
                >
                  {h.isPlaceholder
                    ? null
                    : flexRender(h.column.columnDef.header, h.getContext())}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody className="bg-white divide-y divide-gray-100">
          {table.getRowModel().rows.length === 0 ? (
            <tr>
              <td
                colSpan={columns.length}
                className="px-4 py-8 text-center text-sm text-gray-400 italic"
              >
                No studies have been ingested yet.
              </td>
            </tr>
          ) : (
            table.getRowModel().rows.map((row) => (
              <Fragment key={row.id}>
                <tr key={row.id} className="hover:bg-gray-50">
                  {row.getAllCells().map((cell) => (
                    <td
                      key={cell.id}
                      className="px-4 py-3 text-sm text-gray-700"
                    >
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>

                {/* Ontology editor (inline, below the row) */}
                {editingStudyId === row.original.id && (
                  <tr key={`${row.id}-ontology-editor`}>
                    <td colSpan={columns.length} className="px-4 pb-4">
                      <OntologyEditor
                        studyId={row.original.id}
                        initial={row.original.ontology}
                        isSaving={
                          ontologyMutation.isPending &&
                          ontologyMutation.variables?.studyId === row.original.id
                        }
                        onSave={(ontology) =>
                          ontologyMutation.mutate({
                            studyId: row.original.id,
                            ontology,
                          })
                        }
                        onCancel={() => setEditingStudyId(null)}
                      />
                      {ontologyMutation.isError &&
                        ontologyMutation.variables?.studyId === row.original.id && (
                          <p className="mt-2 text-xs text-red-500">
                            Error: {ontologyMutation.error?.message}
                          </p>
                        )}
                    </td>
                  </tr>
                )}

                {/* Expanded dataset sub-table */}
                {row.getIsExpanded() && (
                  <tr key={`${row.id}-expanded`}>
                    <td colSpan={columns.length} className="px-6 py-3 bg-gray-50">
                      <DatasetSubTable
                        studyId={row.original.id}
                        datasets={row.original.datasets}
                        archivingId={
                          versionMutation.isPending
                            ? (versionMutation.variables ?? null)
                            : null
                        }
                        onNewVersion={(datasetId) =>
                          versionMutation.mutate(datasetId)
                        }
                      />
                      {versionMutation.isError && (
                        <p className="mt-1 text-xs text-red-500">
                          Error: {versionMutation.error?.message}
                        </p>
                      )}
                    </td>
                  </tr>
                )}
              </Fragment>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
