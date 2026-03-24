import DatasetDetailClient from './DatasetDetailClient';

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
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://api:8000';
  const res = await fetch(`${baseUrl}/samples?dataset_id=${datasetId}`, {
    cache: 'no-store',
  });

  if (!res.ok) {
    throw new Error('Failed to load samples');
  }

  const data = await res.json();
  return data.data as SampleRow[];
}

async function fetchFeatures(datasetId: string): Promise<FeatureRow[]> {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://api:8000';
  const res = await fetch(`${baseUrl}/features?dataset_id=${datasetId}`, {
    cache: 'no-store',
  });

  if (!res.ok) {
    throw new Error('Failed to load features');
  }

  const data = await res.json();
  return data.data as FeatureRow[];
}

export default async function DatasetDetail({
  params,
}: {
  params: { id: string };
}) {
  const [samples, features] = await Promise.all([
    fetchSamples(params.id),
    fetchFeatures(params.id),
  ]);

  return (
    <DatasetDetailClient
      datasetId={params.id}
      samples={samples}
      features={features}
    />
  );
}