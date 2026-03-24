"use client";

import React, { ReactNode, useState } from 'react';

interface Tab {
  label: string;
  content: ReactNode;
}

interface RecordTabsProps {
  tabs: Tab[];
}

/**
 * Simple tab component to display record details such as measurements,
 * files and provenance. Tabs use minimal styling to fit the overall
 * scientific design.
 */
export function RecordTabs({ tabs }: RecordTabsProps) {
  const [activeIndex, setActiveIndex] = useState(0);
  return (
    <div>
      <div className="border-b border-gray-200 mb-4">
        <nav className="-mb-px flex space-x-8" aria-label="Tabs">
          {tabs.map((tab, idx) => (
            <button
              key={tab.label}
              onClick={() => setActiveIndex(idx)}
              className={`whitespace-nowrap py-4 px-1 border-b-2 font-medium text-sm ${
                idx === activeIndex
                  ? 'border-emerald-500 text-emerald-600'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </div>
      <div className="mt-4">{tabs[activeIndex].content}</div>
    </div>
  );
}
