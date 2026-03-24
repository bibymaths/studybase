/**
 * Frontend extension templates for the bioinformatics platform.
 *
 * Copy, rename, and adapt these patterns to add new pages, client tables,
 * or ingest modules cleanly.
 */

// ===========================================================================
// TEMPLATE 1: New server page (e.g., src/app/myentity/page.tsx)
// ===========================================================================
//
// import MyEntityTable from './MyEntityTable';
//
// interface MyEntityRow {
//   id: number;
//   name: string;
// }
//
// async function fetchMyEntities(): Promise<MyEntityRow[]> {
//   const baseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';
//   const res = await fetch(`${baseUrl}/my_entity`, { cache: 'no-store' });
//   if (!res.ok) throw new Error('Failed to load entities');
//   const data = await res.json();
//   return data.data as MyEntityRow[];
// }
//
// export default async function MyEntityPage() {
//   const rows = await fetchMyEntities();
//   return (
//     <div className="p-6 space-y-6">
//       <h1 className="text-2xl font-semibold text-gray-800">My Entities</h1>
//       <MyEntityTable rows={rows} />
//     </div>
//   );
// }


// ===========================================================================
// TEMPLATE 2: New client table component (e.g., src/app/myentity/MyEntityTable.tsx)
// ===========================================================================
//
// 'use client';
//
// import Link from 'next/link';
// import type { ColumnDef } from '@tanstack/react-table';
// import { DataTable } from '@bioinfo/ui';
//
// interface MyEntityRow {
//   id: number;
//   name: string;
// }
//
// export default function MyEntityTable({ rows }: { rows: MyEntityRow[] }) {
//   const columns: ColumnDef<MyEntityRow>[] = [
//     {
//       accessorKey: 'name',
//       header: 'Name',
//       cell: ({ row }) => (
//         <Link href={`/myentity/${row.original.id}`} className="text-emerald-600 hover:underline">
//           {row.original.name}
//         </Link>
//       ),
//     },
//   ];
//   return <DataTable columns={columns} data={rows} />;
// }


// ===========================================================================
// TEMPLATE 3: New API proxy route (e.g., src/app/api/myentity/route.ts)
// ===========================================================================
//
// import { NextRequest, NextResponse } from 'next/server';
//
// const API_INTERNAL_URL = process.env.API_INTERNAL_URL || 'http://localhost:8000';
//
// export async function GET(req: NextRequest) {
//   const url = new URL(req.url);
//   const params = url.searchParams.toString();
//   const res = await fetch(`${API_INTERNAL_URL}/my_entity${params ? `?${params}` : ''}`, {
//     cache: 'no-store',
//   });
//   const text = await res.text();
//   return new NextResponse(text, {
//     status: res.status,
//     headers: { 'content-type': 'application/json' },
//   });
// }


// ===========================================================================
// TEMPLATE 4: New detail page with tabs
//   src/app/myentity/[id]/page.tsx  (server)
//   src/app/myentity/[id]/MyEntityDetailClient.tsx  (client)
// ===========================================================================
//
// --- page.tsx (server) ---
// import MyEntityDetailClient from './MyEntityDetailClient';
//
// async function fetchEntity(id: string) {
//   const baseUrl = process.env.API_INTERNAL_URL || 'http://localhost:8000';
//   const res = await fetch(`${baseUrl}/my_entity/${id}`, { cache: 'no-store' });
//   if (!res.ok) throw new Error('Not found');
//   return res.json();
// }
//
// export default async function MyEntityDetailPage({ params }: { params: { id: string } }) {
//   const entity = await fetchEntity(params.id);
//   return <MyEntityDetailClient entity={entity} />;
// }
//
// --- MyEntityDetailClient.tsx (client) ---
// 'use client';
// import { RecordTabs } from '@bioinfo/ui';
//
// export default function MyEntityDetailClient({ entity }: { entity: any }) {
//   return (
//     <div className="p-6 space-y-6">
//       <h1 className="text-2xl font-semibold text-gray-800">{entity.name}</h1>
//       <RecordTabs
//         tabs={[
//           { label: 'Overview', content: <pre>{JSON.stringify(entity, null, 2)}</pre> },
//         ]}
//       />
//     </div>
//   );
// }


// ===========================================================================
// TEMPLATE 5: TanStack Query client fetch hook
// ===========================================================================
//
// 'use client';
// import { useQuery } from '@tanstack/react-query';
//
// async function fetchMyEntity(id: number) {
//   const res = await fetch(`/api/myentity/${id}`);
//   if (!res.ok) throw new Error('Failed to fetch');
//   return res.json();
// }
//
// export function useMyEntity(id: number) {
//   return useQuery({ queryKey: ['myentity', id], queryFn: () => fetchMyEntity(id) });
// }
