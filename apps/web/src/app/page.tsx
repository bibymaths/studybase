import { LandingParticlesBackground } from "@/components/shared/LandingParticlesBackground";
import CreatorProfile from "@/components/shared/CreatorProfile";
import Link from "next/link";

export default function HomePage() {
  return (
    <main className="flex flex-col">
      {/* ── Hero Section ───────────────────────────────── */}
      <section className="relative flex min-h-[calc(100vh-4rem)] items-center justify-center overflow-hidden">
        {/* Particles background */}
        <div className="absolute inset-0 z-0">
          <LandingParticlesBackground />
          {/* Gradient overlay so text is readable */}
          <div className="absolute inset-0 bg-gradient-to-b from-white/70 via-white/80 to-white dark:from-gray-950/70 dark:via-gray-950/80 dark:to-gray-950" />
        </div>

        {/* Hero content */}
        <div className="relative z-10 mx-auto max-w-4xl px-6 py-20 text-center">
          <span className="mb-4 inline-block rounded-full bg-indigo-100 dark:bg-indigo-900/60 px-4 py-1 text-sm font-semibold text-indigo-600 dark:text-indigo-300">
            Standardization · Normalization · Multi-Omics
          </span>
          <h1 className="mt-4 text-5xl font-extrabold leading-tight tracking-tight text-gray-900 dark:text-white sm:text-6xl">
            Analysis-ready{" "}
            <span className="bg-gradient-to-r from-cyan-400 to-indigo-500 bg-clip-text text-transparent">
              multi-omics
            </span>{" "}
            time-series data
          </h1>
          <p className="mt-6 max-w-2xl mx-auto text-lg text-gray-600 dark:text-gray-300">
            ChronosPTM is a manifest-driven standardization and normalization layer
            that transforms heterogeneous PTM, RNA-seq, and time-series datasets into
            a unified, analysis-ready schema for computational modeling.
          </p>
          <div className="mt-10 flex flex-wrap justify-center gap-4">
            <Link href="/studies" className="browse-btn" aria-label="Browse Studies">
              <span className="browse-btn__shine" aria-hidden="true" />
              {/* Arrow icon */}
              <svg
                xmlns="http://www.w3.org/2000/svg"
                width="16"
                height="16"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M5 12h14M12 5l7 7-7 7" />
              </svg>
              Browse Studies
            </Link>
            <Link href="/about" className="rm-btn" aria-label="Read More about ChronosPTM">
              <span className="rm-btn__label">Read More</span>
            </Link>
          </div>
        </div>
      </section>

      {/* ── Feature Highlights ─────────────────────────── */}
      <section className="bg-gray-50 dark:bg-gray-900 py-20 px-6">
        <div className="mx-auto max-w-5xl text-center">
          <h2 className="text-3xl font-bold text-gray-900 dark:text-white">
            Built for computational modeling
          </h2>
          <p className="mt-4 text-gray-600 dark:text-gray-400">
            Every dataset is standardized through a manifest-driven pipeline with strict ontology and provenance metadata.
          </p>
          <div className="mt-12 grid grid-cols-1 gap-8 sm:grid-cols-3">
            {[
              {
                title: "Manifest-Driven Ingestion",
                description:
                  "Validated study manifests enforce structural consistency, modality-specific constraints, and accession linkage at the point of entry.",
                icon: "📐",
              },
              {
                title: "Unified Multi-Omics Schema",
                description:
                  "RNA-seq, PTM, and time-series data share a single feature–sample–measurement model for cross-modality integration.",
                icon: "🧬",
              },
              {
                title: "Ontology-Controlled Metadata",
                description:
                  "NCBI Taxonomy, tissue, disease, and cell-type terms are integrated into every study with completeness scoring.",
                icon: "🏷️",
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

