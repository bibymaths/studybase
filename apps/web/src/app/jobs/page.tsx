'use client';

import React, { useState } from 'react';
import { JobForm, JobStatus } from '@bioinfo/ui';

export default function JobsPage() {
  const [jobId, setJobId] = useState<number | null>(null);

  const handleJobSubmitted = (job: any) => {
    setJobId(job.id);
  };

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-semibold text-gray-800">Sequence Alignment Jobs</h1>
      {/*
        apiBaseUrl is set to "/api" so that JobForm and JobStatus route
        through Next.js proxy routes (/api/jobs and /api/jobs/:id).
        This means the browser never directly calls http://api:8000 which
        is only reachable inside the Docker network.
      */}
      <JobForm apiBaseUrl="/api" onSubmitted={handleJobSubmitted} />
      {jobId !== null && (
        <div className="mt-8">
          <h2 className="text-xl font-semibold text-gray-700">Job Status</h2>
          <JobStatus apiBaseUrl="/api" jobId={jobId} />
        </div>
      )}
    </div>
  );
}
