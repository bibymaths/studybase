'use client';

import { useEffect, useState } from 'react';

interface MatrixResponse {
  dataset_id: number;
  samples: { id: number; name: string }[];
  rows: {
    feature_id: number;
    feature_name: string;
    feature_type: string;
    values: (number | null)[];
  }[];
  summary: {
    n_samples: number;
    n_features: number;
    n_measurements: number;
  };
}

export default function MatrixClient({
  datasetId,
}: {
  datasetId: string;
}) {
  const [data, setData] = useState<MatrixResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const run = async () => {
      try {
        const res = await fetch(`/api/matrix-proxy?datasetId=${datasetId}`);
        if (!res.ok) {
          throw new Error('Failed to load matrix');
        }
        const json = await res.json();
        setData(json);
      } catch (err: any) {
        setError(err.message || 'Failed to load matrix');
      } finally {
        setLoading(false);
      }
    };

    run();
  }, [datasetId]);

  if (loading) return <div className="text-sm text-gray-500">Loading matrix…</div>;
  if (error) return <div className="text-sm text-red-600">{error}</div>;
  if (!data) return <div className="text-sm text-gray-500">No matrix data.</div>;

  return (
    <div className="space-y-4">
      <div className="rounded-md border bg-white p-4 shadow-sm">
        <div className="text-sm text-gray-700">
          Samples: {data.summary.n_samples} · Features: {data.summary.n_features} · Measurements: {data.summary.n_measurements}
        </div>
      </div>

      <div className="overflow-x-auto rounded-md border bg-white shadow-sm">
        <table className="min-w-full text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-3 py-2 text-left font-medium text-gray-600">Feature</th>
              <th className="px-3 py-2 text-left font-medium text-gray-600">Type</th>
              {data.samples.map((sample) => (
                <th key={sample.id} className="px-3 py-2 text-left font-medium text-gray-600">
                  {sample.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row) => (
              <tr key={row.feature_id} className="border-t">
                <td className="px-3 py-2">{row.feature_name}</td>
                <td className="px-3 py-2 text-gray-500">{row.feature_type}</td>
                {row.values.map((value, idx) => (
                  <td key={idx} className="px-3 py-2">
                    {value === null || value === undefined ? '—' : Number(value).toFixed(2)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}