import Link from 'next/link';

export default function HomePage() {
  return (
    <main className="min-h-screen flex flex-col items-center justify-center p-8">
      <h1 className="text-3xl font-bold mb-4">Bioinformatics Data Platform</h1>
      <p className="mb-6 text-center text-gray-600 max-w-md">
        Explore studies, datasets, samples and run sequence alignment jobs on your biological data.
      </p>
      <div className="space-x-4">
        <Link href="/studies" className="px-4 py-2 bg-emerald-600 text-white rounded-md shadow hover:bg-emerald-700">
          Browse Studies
        </Link>
        <Link href="/jobs" className="px-4 py-2 bg-emerald-600 text-white rounded-md shadow hover:bg-emerald-700">
          Run Job
        </Link>
      </div>
    </main>
  );
}