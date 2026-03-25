import { DottedMap } from "@/registry/magicui/dotted-map";
import CreatorProfile from "@/components/shared/CreatorProfile";

export const metadata = {
  title: "About · ChronosPTM",
  description: "Learn about the ChronosPTM bioinformatics platform",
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
              Existing repositories for post-translational modification (PTM) and
              RNA-seq data — such as PRIDE and GEO — provide raw data access but
              lack enforced provenance schemas, controlled-vocabulary metadata, and
              interactive time-course visualisation. Researchers studying dynamic
              biological processes (e.g., circadian regulation, drug treatment
              kinetics, or developmental transitions) are forced to manually
              harmonise heterogeneous datasets, with no standardised representation
              of experimental time points, biological replicates, or sample
              hierarchies. ChronosPTM was conceived to fill this gap: a curated,
              versioned data warehouse with a machine-readable study manifest that
              enforces ontology terms at ingest time.
            </p>
          </div>

          {/* Impact on research */}
          <div>
            <h2 className="text-2xl font-bold text-gray-900 dark:text-white mb-3">
              Impact on research
            </h2>
            <p className="text-gray-600 dark:text-gray-300 leading-relaxed">
              By combining strict FAIR metadata standards with a high-performance
              browser-native stack (WebGL heatmaps, canvas-rendered expression
              matrices, and progressive data loading), ChronosPTM enables
              zero-compute visual discovery of multi-omics datasets directly in the
              browser — no local installation or cloud job submission required.
              Biologists can immediately compare expression trajectories across
              time points, overlay PTM signals on RNA-seq abundance, and export
              analysis-ready data tables. For computational researchers, the
              platform exposes a typed REST API with full-text and ontology-faceted
              search, making programmatic access and downstream ML pipelines
              straightforward.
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
              Mishra, A. (<span className="italic">year</span>). ChronosPTM: A curated,
              high-performance platform for time-series PTM and RNA-seq data.{" "}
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
