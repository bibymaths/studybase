'use client';
import MatrixClient from './MatrixClient';
import TimeSeriesChart from './TimeSeriesChart';
import TrajectoryGrid from './TrajectoryGrid';
import DatasetDistributionView from './DatasetDistributionView';
import BackButton from '@/components/ui/BackButton';

import { DataTable, RecordTabs, MatrixView } from '@studybase/ui';
import type { ColumnDef } from '@tanstack/react-table';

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

export default function DatasetDetailClient({
  datasetId,
  samples,
  features,
}: {
  datasetId: string;
  samples: SampleRow[];
  features: FeatureRow[];
}) {
  const sampleColumns: ColumnDef<SampleRow>[] = [
    {
      accessorKey: 'name',
      header: 'Sample Name',
      cell: ({ row }) => <span>{row.original.name}</span>,
    },
    { accessorKey: 'sample_type', header: 'Type' },
  ];

  const featureColumns: ColumnDef<FeatureRow>[] = [
    {
      accessorKey: 'name',
      header: 'Feature Name',
      cell: ({ row }) => <span>{row.original.name}</span>,
    },
    { accessorKey: 'feature_type', header: 'Type' },
  ];

  return (
    <div className="p-6 space-y-6">
      <BackButton fallback="/studies" label="Back to Studies" />
      <h1 className="text-2xl font-semibold text-gray-800">Dataset {datasetId}</h1>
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
            content: <MatrixClient datasetId={datasetId} />
          },
          {
            label: 'Chart',
            content: <TimeSeriesChart datasetId={datasetId} />,
          },
          {
            label: 'Distribution',
            content: (
              <DatasetDistributionView
                datasetId={datasetId}
                samples={samples}
              />
            ),
          },
          {
            label: 'Trajectory Grid',
            content: (
              <TrajectoryGrid datasetId={datasetId} features={features} />
            ),
          },
        ]}
      />
    </div>
  );
}