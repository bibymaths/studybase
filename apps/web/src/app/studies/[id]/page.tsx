import { DataTable } from '@bioinfo/ui';
import type { ColumnDef } from '@tanstack/react-table';
import Link from 'next/link';

interface DatasetRow {
  id: number;
  name: string;
  modality: string;
  description?: string;
}

async function fetchDatasets(studyId: string): Promise<DatasetRow[]> {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';
  const res = await fetch(`${baseUrl}/datasets?study_id=${studyId}`);
  if (!res.ok) {
    throw new Error('Failed to load datasets');
  }
  const data = await res.json();
  return data.data as DatasetRow[];
}

export default async function StudyDetail({ params }: { params: { id: string } }) {
  const datasets = await fetchDatasets(params.id);
  const columns: ColumnDef<DatasetRow>[] = [
    {
      accessorKey: 'name',
      header: 'Dataset Name',
      cell: ({ row }) => (
        <Link href={`/datasets/${row.original.id}`} className="text-emerald-600 hover:underline">
          {row.original.name}
        </Link>
      ),
    },
    { accessorKey: 'modality', header: 'Modality' },
    { accessorKey: 'description', header: 'Description' },
  ];
  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-semibold text-gray-800">Study {params.id}</h1>
      <h2 className="text-xl font-semibold text-gray-700">Datasets</h2>
      <DataTable columns={columns} data={datasets} />
    </div>
  );
}