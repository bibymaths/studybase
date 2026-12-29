'use client';

import Link from 'next/link';
import type { ColumnDef } from '@tanstack/react-table';
import { DataTable } from '@studybase/ui';

interface DatasetRow {
  id: number;
  name: string;
  modality: string;
  description?: string;
}

export default function StudyDatasetsTable({
  datasets,
}: {
  datasets: DatasetRow[];
}) {
  const columns: ColumnDef<DatasetRow>[] = [
    {
      accessorKey: 'name',
      header: 'Dataset Name',
      cell: ({ row }) => (
        <Link
          href={`/datasets/${row.original.id}`}
          className="text-emerald-600 hover:underline"
        >
          {row.original.name}
        </Link>
      ),
    },
    {
      accessorKey: 'modality',
      header: 'Modality',
    },
    {
      accessorKey: 'description',
      header: 'Description',
    },
  ];

  return <DataTable columns={columns} data={datasets} />;
}