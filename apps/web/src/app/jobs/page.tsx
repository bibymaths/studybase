'use client';

import React, { useState } from 'react';
import { JobForm, JobStatus } from '@bioinfo/ui';

export default function JobsPage() {
  const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';
  const [jobId, setJobId] = useState<number | null>(null);

  const handleJobSubmitted = (job: any) => {
    setJobId(job.id);
  };

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-semibold text-gray-800">Sequence Alignment Jobs</h1>
      {/* Job submission form */}
      {/* We wrap JobForm to capture the returned job and update our local state. */}
      <JobFormWrapper apiBaseUrl={apiBaseUrl} onSubmitted={handleJobSubmitted} />
      {jobId && (
        <div className="mt-8">
          <h2 className="text-xl font-semibold text-gray-700">Job Status</h2>
          <JobStatus apiBaseUrl={apiBaseUrl} jobId={jobId} />
        </div>
      )}
    </div>
  );
}

interface JobFormWrapperProps {
  apiBaseUrl: string;
  onSubmitted: (job: any) => void;
}

function JobFormWrapper({ apiBaseUrl, onSubmitted }: JobFormWrapperProps) {
  return (
    <div>
      <JobForm apiBaseUrl={apiBaseUrl} onSubmitted={onSubmitted} />
    </div>
  );
}