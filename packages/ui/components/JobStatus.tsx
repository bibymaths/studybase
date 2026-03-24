"use client";

import React, { useEffect, useState } from 'react';

interface JobStatusProps {
  apiBaseUrl: string;
  jobId: number;
  pollInterval?: number;
}

export function JobStatus({ apiBaseUrl, jobId, pollInterval = 3000 }: JobStatusProps) {
  const [job, setJob] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let timer: NodeJS.Timeout;
    const fetchStatus = async () => {
      try {
        const res = await fetch(`${apiBaseUrl}/jobs/${jobId}`);
        if (!res.ok) {
          throw new Error('Failed to fetch job');
        }
        const data = await res.json();
        setJob(data);
        if (data.status !== 'completed' && data.status !== 'failed') {
          timer = setTimeout(fetchStatus, pollInterval);
        }
      } catch (err: any) {
        setError(err.message);
      }
    };
    fetchStatus();
    return () => {
      if (timer) clearTimeout(timer);
    };
  }, [apiBaseUrl, jobId, pollInterval]);

  if (error) {
    return <p className="text-red-500">{error}</p>;
  }
  if (!job) {
    return <p className="text-gray-500">Loading…</p>;
  }
  return (
    <div className="space-y-2">
      <p className="text-sm text-gray-700">Status: {job.status}</p>
      {job.error_message && <p className="text-red-500 text-sm">Error: {job.error_message}</p>}
      {job.logs && job.logs.length > 0 && (
        <div className="max-h-40 overflow-auto bg-gray-50 border rounded-md p-2">
          {job.logs.map((log: any, idx: number) => (
            <div key={idx} className="text-xs text-gray-600">
              <span className="font-mono text-gray-500">[{new Date(log.timestamp).toLocaleTimeString()}]</span> {log.level.toUpperCase()}: {log.message}
            </div>
          ))}
        </div>
      )}
      {job.result_file_id && (
        <a
          href={`${apiBaseUrl}/files/${job.result_file_id}`}
          className="text-emerald-600 hover:underline text-sm"
        >
          Download Result
        </a>
      )}
    </div>
  );
}
