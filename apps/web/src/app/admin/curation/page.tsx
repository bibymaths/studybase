import { redirect } from 'next/navigation';

import { apiBaseUrl, currentUser, hasRole, serverAuthHeaders } from '@/server/auth';

import CurationDashboard from './CurationDashboard';

export const dynamic = 'force-dynamic';

export interface DatasetCurationInfo {
  id: number;
  name: string;
  modality: string;
  status: string | null;
  version: number;
  version_tag: string;
  is_archived: boolean;
  dataset_qc_metrics: Record<string, unknown> | null;
}

export interface StudyCurationRow {
  id: number;
  name: string;
  description: string | null;
  ontology: Record<string, unknown> | null;
  accessions: Record<string, unknown> | null;
  created_at: string | null;
  datasets: DatasetCurationInfo[];
  ontology_completeness: number;
}

async function fetchCurationData(): Promise<StudyCurationRow[]> {
  const res = await fetch(`${apiBaseUrl()}/admin/curation`, {
    cache: 'no-store',
    headers: await serverAuthHeaders(),
  });
  if (!res.ok) {
    throw new Error('Failed to load curation data');
  }
  const data = await res.json();
  return data.data as StudyCurationRow[];
}

export default async function CurationPage() {
  // Curators and admins only; anyone else logs in first.
  if (!hasRole(await currentUser(), 'curator')) redirect('/login?next=/admin/curation');
  const rows = await fetchCurationData();

  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-gray-800">
            Curator Dashboard
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Manage ingested studies, review QA/QC status, edit ontology tags,
            and trigger dataset versioning.
          </p>
        </div>
        <span className="text-sm text-gray-400">
          {rows.length} {rows.length === 1 ? 'study' : 'studies'} ingested
        </span>
      </div>
      <CurationDashboard initialData={rows} />
    </div>
  );
}
