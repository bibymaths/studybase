import { DataTable } from '@bioinfo/ui';
import type { ColumnDef } from '@tanstack/react-table';
import Link from 'next/link';

interface StudyRow {
  id: number;
  name: string;
  description?: string;
}

async function fetchStudies(): Promise<StudyRow[]> {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';
  const res = await fetch(`${baseUrl}/studies`);
  if (!res.ok) {
    throw new Error('Failed to load studies');
  }
  const data = await res.json();
  return data.data as StudyRow[];
}

export default async function StudiesPage() {
  const studies = await fetchStudies();
  const columns: ColumnDef<StudyRow>[] = [
    {
      accessorKey: 'name',
      header: 'Study Name',
      cell: ({ row }) => (
        <Link href={`/studies/${row.original.id}`} className="text-emerald-600 hover:underline">
          {row.original.name}
        </Link>
      ),
    },
    {
      accessorKey: 'description',
      header: 'Description',
    },
  ];
  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-semibold text-gray-800">Studies</h1>
      <DataTable columns={columns} data={studies} />
    </div>
  );
}