import StudiesTable from './StudiesTable';
import StudiesSearchPanel from './StudiesSearchPanel';

interface StudyRow {
  id: number;
  name: string;
  description?: string;
}

async function fetchStudies(): Promise<StudyRow[]> {
  const baseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';
  const res = await fetch(`${baseUrl}/studies`, { cache: 'no-store' });

  if (!res.ok) {
    throw new Error('Failed to load studies');
  }

  const data = await res.json();
  return data.data as StudyRow[];
}

export default async function StudiesPage() {
  const studies = await fetchStudies();

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-semibold text-gray-800">Studies</h1>
      <StudiesSearchPanel />
      <div>
        <h2 className="text-base font-semibold text-gray-700 mb-3">All Studies</h2>
        <StudiesTable studies={studies} />
      </div>
    </div>
  );
}