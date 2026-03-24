"use client";

import React, { useState } from 'react';

interface JobFormProps {
  apiBaseUrl: string;
  /** Callback invoked with the job response after successful submission */
  onSubmitted?: (job: any) => void;
}

export function JobForm({ apiBaseUrl, onSubmitted }: JobFormProps) {
  const [seqA, setSeqA] = useState('');
  const [seqB, setSeqB] = useState('');
  const [jobType, setJobType] = useState('global_alignment');
  const [loading, setLoading] = useState(false);
  const [job, setJob] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  const submitJob = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${apiBaseUrl}/jobs`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          job_type: jobType,
          input_sequence_a: seqA,
          input_sequence_b: seqB,
        }),
      });
      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.detail || 'Job submission failed');
      }
      const data = await res.json();
      setJob(data);
      if (onSubmitted) onSubmitted(data);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={submitJob} className="space-y-4">
      <div>
        <label className="block text-sm font-medium text-gray-700">Job Type</label>
        <select
          value={jobType}
          onChange={(e) => setJobType(e.target.value)}
          className="mt-1 block w-full border-gray-300 rounded-md shadow-sm focus:border-emerald-500 focus:ring-emerald-500"
        >
          <option value="global_alignment">Global Alignment</option>
          <option value="local_alignment">Local Alignment</option>
          <option value="lcs">Longest Common Subsequence</option>
        </select>
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700">Sequence A</label>
        <textarea
          required
          value={seqA}
          onChange={(e) => setSeqA(e.target.value)}
          className="mt-1 block w-full border-gray-300 rounded-md shadow-sm focus:border-emerald-500 focus:ring-emerald-500"
        />
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700">Sequence B</label>
        <textarea
          required
          value={seqB}
          onChange={(e) => setSeqB(e.target.value)}
          className="mt-1 block w-full border-gray-300 rounded-md shadow-sm focus:border-emerald-500 focus:ring-emerald-500"
        />
      </div>
      <button
        type="submit"
        disabled={loading}
        className="inline-flex items-center px-4 py-2 border border-transparent text-sm font-medium rounded-md shadow-sm text-white bg-emerald-600 hover:bg-emerald-700 focus:outline-none"
      >
        {loading ? 'Submitting...' : 'Submit Job'}
      </button>
      {error && <p className="text-red-500 text-sm">{error}</p>}
      {job && (
        <div className="mt-4 p-4 border rounded-md bg-gray-50">
          <p className="text-sm text-gray-700">Job submitted successfully. ID: {job.id}</p>
          <p className="text-xs text-gray-500">Status: {job.status}</p>
        </div>
      )}
    </form>
  );
}
