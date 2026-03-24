import StudiesTable from './StudiesTable';

interface StudyRow {
  id: number;
  name: string;
  description?: string;
}

async function fetchStudies(): Promise<StudyRow[]> {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://api:8000';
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
      <StudiesTable studies={studies} />
    </div>
  );
}