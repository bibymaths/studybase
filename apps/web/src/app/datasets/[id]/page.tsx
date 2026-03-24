import { DataTable, RecordTabs, MatrixView } from '@bioinfo/ui';
import type { ColumnDef } from '@tanstack/react-table';
import Link from 'next/link';

interface SampleRow {
  id: number;
  name: string;
  sample_type?: string;
}

interface FeatureRow {
  id: number;
  name: string;
  feature_type: string;
}

async function fetchSamples(datasetId: string): Promise<SampleRow[]> {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';
  const res = await fetch(`${baseUrl}/samples?dataset_id=${datasetId}`);
  if (!res.ok) {
    throw new Error('Failed to load samples');
  }
  const data = await res.json();
  return data.data as SampleRow[];
}

async function fetchFeatures(datasetId: string): Promise<FeatureRow[]> {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';
  const res = await fetch(`${baseUrl}/features?dataset_id=${datasetId}`);
  if (!res.ok) {
    throw new Error('Failed to load features');
  }
  const data = await res.json();
  return data.data as FeatureRow[];
}

export default async function DatasetDetail({ params }: { params: { id: string } }) {
  const [samples, features] = await Promise.all([
    fetchSamples(params.id),
    fetchFeatures(params.id),
  ]);
  const sampleColumns: ColumnDef<SampleRow>[] = [
    {
      accessorKey: 'name',
      header: 'Sample Name',
      cell: ({ row }) => (
        <span>{row.original.name}</span>
      ),
    },
    { accessorKey: 'sample_type', header: 'Type' },
  ];
  const featureColumns: ColumnDef<FeatureRow>[] = [
    {
      accessorKey: 'name',
      header: 'Feature Name',
      cell: ({ row }) => (
        <span>{row.original.name}</span>
      ),
    },
    { accessorKey: 'feature_type', header: 'Type' },
  ];
  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-semibold text-gray-800">Dataset {params.id}</h1>
      <RecordTabs
        tabs={[
          {
            label: 'Samples',
            content: <DataTable columns={sampleColumns} data={samples} />,
          },
          {
            label: 'Features',
            content: <DataTable columns={featureColumns} data={features} />,
          },
          {
            label: 'Matrix',
            content: <MatrixView summary="Preview of measurement matrix will appear here." />,
          },
        ]}
      />
    </div>
  );
}