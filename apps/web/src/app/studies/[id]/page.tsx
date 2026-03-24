import StudyDatasetsTable from './StudyDatasetsTable';

interface DatasetRow {
  id: number;
  name: string;
  modality: string;
  description?: string;
}

async function fetchDatasets(studyId: string): Promise<DatasetRow[]> {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://api:8000';
  const res = await fetch(`${baseUrl}/datasets?study_id=${studyId}`, {
    cache: 'no-store',
  });

  if (!res.ok) {
    throw new Error('Failed to load datasets');
  }

  const data = await res.json();
  return data.data as DatasetRow[];
}

export default async function StudyDetail({
  params,
}: {
  params: { id: string };
}) {
  const datasets = await fetchDatasets(params.id);

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-semibold text-gray-800">Study {params.id}</h1>
      <h2 className="text-xl font-semibold text-gray-700">Datasets</h2>
      <StudyDatasetsTable datasets={datasets} />
    </div>
  );
}