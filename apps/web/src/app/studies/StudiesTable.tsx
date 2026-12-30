'use client';

import Link from 'next/link';
import { DataTable, type DataTableColumn } from '@studybase/ui';

interface StudyRow {
  id: number;
  name: string;
  description?: string;
}

export default function StudiesTable({ studies }: { studies: StudyRow[] }) {
  const columns: DataTableColumn<StudyRow>[] = [
    {
      accessorKey: 'name',
      header: 'Study Name',
      cell: ({ row }) => (
        <Link
          href={`/studies/${row.original.id}`}
          className="text-emerald-600 hover:underline"
        >
          {row.original.name}
        </Link>
      ),
    },
    {
      accessorKey: 'description',
      header: 'Description',
    },
  ];

  return <DataTable columns={columns} data={studies} />;
}