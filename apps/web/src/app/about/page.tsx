import { DottedMap } from "@/registry/magicui/dotted-map";
import CreatorProfile from "@/components/shared/CreatorProfile";

export const metadata = {
  title: "About · ChronosPTM",
  description: "Learn about ChronosPTM — a manifest-driven standardization and normalization layer for analysis-ready multi-omics time-series data",
};

export default function AboutPage() {
  const markers = [
    { lat: 20.5937, lng: 78.9629, countryCode: "in", label: "India", color: "#6366f1" },
    { lat: 51.1657, lng: 10.4515, countryCode: "de", label: "Germany", color: "#06b6d4" },
  ];

  return (
    <main className="flex flex-col">
      {/* ── Map Hero ───────────────────────────────────── */}
      <section className="relative bg-gray-50 dark:bg-gray-900 py-16 px-6 overflow-hidden">
        <div className="mx-auto max-w-5xl text-center">
          <span className="mb-4 inline-block rounded-full bg-cyan-100 dark:bg-cyan-900/40 px-4 py-1 text-sm font-semibold text-cyan-600 dark:text-cyan-300">
            Global Collaboration
          </span>
          <h1 className="text-4xl font-extrabold text-gray-900 dark:text-white sm:text-5xl">
            About{" "}
            <span className="bg-gradient-to-r from-cyan-400 to-indigo-500 bg-clip-text text-transparent">
              ChronosPTM
            </span>
          </h1>
          <p className="mt-4 text-gray-500 dark:text-gray-400">
            Developed across India and Germany
          </p>
        </div>

        <div className="mx-auto mt-10 max-w-4xl">
          <DottedMap
            markers={markers}
            lineColor="#6366f1"
            dotColor="#d1d5db"
            className="rounded-xl overflow-hidden"
          />
        </div>
      </section>

      {/* ── Narrative ──────────────────────────────────── */}
      <section className="py-16 px-6 bg-white dark:bg-gray-950">
        <div className="mx-auto max-w-3xl space-y-10">

          {/* Why was it needed */}
          <div>
            <h2 className="text-2xl font-bold text-gray-900 dark:text-white mb-3">
              Why ChronosPTM was needed
            </h2>
            <p className="text-gray-600 dark:text-gray-300 leading-relaxed">
              Publicly deposited omics data — RNA-seq count tables, mass-spectrometry
              intensities, PTM quantifications — is not analysis-ready. Raw outputs
              arrive in instrument-specific formats (MaxQuant evidence files,
              chromatogram peak lists, heterogeneous count matrices), metadata is
              inconsistent or absent, and no unified manifest links samples, features,
              and measurements across modalities. Computational modeling workflows —
              ODE/PDE systems, machine-learning and deep-learning pipelines — require
              clean, structured, harmonized input with aligned feature–sample–measurement
              schemas and controlled metadata. ChronosPTM was built to fill this gap:
              a manifest-driven standardization and normalization layer that enforces
              structural consistency, normalizes quantitative values, integrates
              ontology-controlled metadata, and produces a unified schema across all
              ingested studies.
            </p>
          </div>

          {/* Impact on research */}
          <div>
            <h2 className="text-2xl font-bold text-gray-900 dark:text-white mb-3">
              Impact on research
            </h2>
            <p className="text-gray-600 dark:text-gray-300 leading-relaxed">
              ChronosPTM produces analysis-ready datasets in a unified
              feature–sample–measurement schema with explicit units, measurement types,
              and ontology-controlled metadata — directly consumable by ODE/PDE solvers,
              ML/DL frameworks, and statistical pipelines. Cross-modality alignment
              (RNA-seq, PTM, time-series) in a single relational schema enables
              integrative modeling tasks without ad-hoc reformatting. Time-series data
              is treated as a first-class modality with explicit temporal metadata,
              supporting trajectory-based modeling out of the box. Secondary
              capabilities — search, visualization, and API access — are built on
              top of this standardized data layer.
            </p>
          </div>

          {/* How to cite */}
          <div>
            <h2 className="text-2xl font-bold text-gray-900 dark:text-white mb-3">
              How to cite ChronosPTM
            </h2>
            <p className="text-gray-600 dark:text-gray-300 leading-relaxed mb-4">
              If you use ChronosPTM in your research, please cite the platform as
              follows (update with the published reference once available):
            </p>
            <div className="rounded-lg bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700 p-4 font-mono text-sm text-gray-700 dark:text-gray-300">
              Mishra, A. (<span className="italic">year</span>). ChronosPTM: A
              manifest-driven standardization and normalization layer for
              analysis-ready multi-omics time-series data.{" "}
              <span className="italic">Journal Name</span>,{" "}
              <span className="italic">volume</span>(<span className="italic">issue</span>).
              https://doi.org/[DOI-placeholder]
            </div>
          </div>
        </div>
      </section>

      {/* ── Creator Profile ────────────────────────────── */}
      <section className="py-16 px-6 bg-gray-50 dark:bg-gray-900">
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
