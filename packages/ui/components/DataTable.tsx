"use client";

import React from 'react';
import { flexRender, tableFeatures, useTable, type ColumnDef } from '@tanstack/react-table';

/** The table features DataTable uses: the core only (no sorting or filtering). */
export const dataTableFeatures = tableFeatures({});

/** A column of a DataTable over rows of type T. */
export type DataTableColumn<T extends object> = ColumnDef<typeof dataTableFeatures, T, any>;

interface DataTableProps<T extends object> {
  columns: DataTableColumn<T>[];
  data: T[];
}

export function DataTable<T extends object>({ columns, data }: DataTableProps<T>) {
  const table = useTable({ features: dataTableFeatures, columns, data });
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-gray-200">
        <thead className="bg-gray-50">
          {table.getHeaderGroups().map((headerGroup) => (
            <tr key={headerGroup.id}>
              {headerGroup.headers.map((header) => (
                <th
                  key={header.id}
                  className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider"
                >
                  {header.isPlaceholder ? null : flexRender(header.column.columnDef.header, header.getContext())}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody className="bg-white divide-y divide-gray-200">
          {table.getRowModel().rows.map((row) => (
            <tr key={row.id} className="hover:bg-gray-50">
              {row.getAllCells().map((cell) => (
                <td key={cell.id} className="px-4 py-2 whitespace-nowrap text-sm text-gray-700">
                  {flexRender(cell.column.columnDef.cell, cell.getContext())}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
