"use client";

import React from 'react';

interface MatrixViewProps {
  summary: string;
}

/**
 * Displays a matrix preview and summary statistics. Provides export
 * buttons for CSV and Parquet. Real data export functionality should
 * be implemented via API endpoints that deliver the appropriate
 * format.
 */
export function MatrixView({ summary }: MatrixViewProps) {
  return (
    <div className="space-y-4">
      <div className="p-4 bg-white shadow rounded-md">
        <p className="text-sm text-gray-700">{summary}</p>
      </div>
      <div className="flex space-x-2">
        <button className="px-3 py-2 bg-emerald-600 text-white text-sm rounded-md shadow-sm hover:bg-emerald-700">Export CSV</button>
        <button className="px-3 py-2 bg-emerald-600 text-white text-sm rounded-md shadow-sm hover:bg-emerald-700">Export Parquet</button>
      </div>
    </div>
  );
}
