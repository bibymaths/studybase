"use client";

import React, { ReactNode } from 'react';

interface BrowseShellProps {
  title: string;
  sidebar?: ReactNode;
  searchBar?: ReactNode;
  children: ReactNode;
}

/**
 * Provides a consistent layout for browse pages. Includes an optional
 * left sidebar for filters and a top search bar. The content area is
 * scrollable and uses whitespace to emphasise scientific data.
 */
export function BrowseShell({ title, sidebar, searchBar, children }: BrowseShellProps) {
  return (
    <div className="flex min-h-screen bg-gray-50">
      {sidebar && (
        <aside className="w-64 bg-white shadow-sm border-r border-gray-200 p-4">
          {sidebar}
        </aside>
      )}
      <main className="flex-1 p-6 space-y-4 overflow-auto">
        <header className="space-y-2">
          <h1 className="text-2xl font-semibold text-gray-800">{title}</h1>
          {searchBar}
        </header>
        <section>{children}</section>
      </main>
    </div>
  );
}
