import { FlickeringGrid } from "@/registry/magicui/flickering-grid";
import CreatorProfile from "@/components/shared/CreatorProfile";
import Link from "next/link";

export default function HomePage() {
  return (
    <main className="flex flex-col">
      {/* ── Hero Section ───────────────────────────────── */}
      <section className="relative flex min-h-[calc(100vh-4rem)] items-center justify-center overflow-hidden">
        {/* Flickering grid background */}
        <div className="absolute inset-0 z-0">
          <FlickeringGrid
            className="h-full w-full"
            squareSize={4}
            gridGap={6}
            flickerChance={0.15}
            color="rgb(99, 102, 241)"
            maxOpacity={0.25}
          />
          {/* Gradient overlay so text is readable */}
          <div className="absolute inset-0 bg-gradient-to-b from-white/60 via-white/80 to-white dark:from-gray-950/60 dark:via-gray-950/80 dark:to-gray-950" />
        </div>

        {/* Hero content */}
        <div className="relative z-10 mx-auto max-w-4xl px-6 py-20 text-center">
          <span className="mb-4 inline-block rounded-full bg-indigo-100 dark:bg-indigo-900/60 px-4 py-1 text-sm font-semibold text-indigo-600 dark:text-indigo-300">
            Bioinformatics · Time-Series · Multi-Omics
          </span>
          <h1 className="mt-4 text-5xl font-extrabold leading-tight tracking-tight text-gray-900 dark:text-white sm:text-6xl">
            Unlock the{" "}
            <span className="bg-gradient-to-r from-cyan-400 to-indigo-500 bg-clip-text text-transparent">
              temporal dimension
            </span>{" "}
            of your PTM data
          </h1>
          <p className="mt-6 max-w-2xl mx-auto text-lg text-gray-600 dark:text-gray-300">
            ChronosPTM is a high-performance platform for exploring, standardising, and
            visually discovering time-course post-translational modification and RNA-seq
            datasets — with zero compute overhead on the client side.
          </p>
          <div className="mt-10 flex flex-wrap justify-center gap-4">
            <Link
              href="/studies"
              className="rounded-lg bg-indigo-600 px-6 py-3 text-sm font-semibold text-white shadow hover:bg-indigo-700 transition-colors"
            >
              Browse Studies
            </Link>
            <Link
              href="/about"
              className="rounded-lg border border-gray-300 dark:border-gray-600 px-6 py-3 text-sm font-semibold text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
            >
              Learn More
            </Link>
          </div>
        </div>
      </section>

      {/* ── Feature Highlights ─────────────────────────── */}
      <section className="bg-gray-50 dark:bg-gray-900 py-20 px-6">
        <div className="mx-auto max-w-5xl text-center">
          <h2 className="text-3xl font-bold text-gray-900 dark:text-white">
            Built for rigorous science
          </h2>
          <p className="mt-4 text-gray-600 dark:text-gray-400">
            Every dataset is curated with strict ontology and provenance metadata.
          </p>
          <div className="mt-12 grid grid-cols-1 gap-8 sm:grid-cols-3">
            {[
              {
                title: "Strict Provenance",
                description:
                  "Full PRIDE/GEO/SRA accession linkage and versioned dataset lineage.",
                icon: "🔬",
              },
              {
                title: "Interactive Visualisation",
                description:
                  "Zero-compute heatmaps, trajectory plots, and distribution views powered by WebGL.",
                icon: "📊",
              },
              {
                title: "FAIR Data",
                description:
                  "Ontology-driven metadata with NCBI Taxonomy, tissue, disease, and cell-type terms.",
                icon: "🧬",
              },
            ].map((feature) => (
              <div
                key={feature.title}
                className="rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-950 p-6 text-left shadow-sm"
              >
                <div className="text-3xl">{feature.icon}</div>
                <h3 className="mt-4 text-lg font-semibold text-gray-900 dark:text-white">
                  {feature.title}
                </h3>
                <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
                  {feature.description}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── Creator Profile ────────────────────────────── */}
      <section className="py-20 px-6 bg-white dark:bg-gray-950">
        <div className="mx-auto max-w-7xl text-center">
          <h2 className="text-2xl font-bold text-gray-900 dark:text-white mb-2">
            Project Creator
          </h2>
          <p className="text-gray-500 dark:text-gray-400 mb-10 text-sm">
            ChronosPTM is developed and maintained by
          </p>
          <CreatorProfile />
        </div>
      </section>
    </main>
  );
}

