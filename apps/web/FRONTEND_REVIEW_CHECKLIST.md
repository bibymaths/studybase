# Frontend Review Checklist — JSONB Ontology Object Mapping

This checklist covers the Next.js files that consume the `ontology`,
`publication`, and `accessions` JSONB blobs returned by the API.  Review
each file to confirm that the UI safely accesses nested keys (e.g.
`ontology?.ncbi_taxon_id`) without throwing `undefined` runtime errors
and that the data is displayed correctly.

---

## Studies

### `apps/web/src/app/studies/page.tsx`
- [ ] `fetchStudies()` parses `data.data` correctly and the `StudyRow`
      interface includes `ontology`, `accessions` if they are rendered.
- [ ] No direct property access on `ontology.*` without optional chaining
      (`ontology?.ncbi_taxon_id`, `ontology?.tissue_bto`, etc.).

### `apps/web/src/app/studies/StudiesTable.tsx`
- [ ] If `ontology` or `accessions` columns are added to the table, they
      use optional chaining (`row.original.ontology?.ncbi_taxon_id`).
- [ ] No `JSON.stringify(undefined)` calls that could produce the string
      `"undefined"` in the UI.

### `apps/web/src/app/studies/[id]/page.tsx`
- [ ] The study detail page fetches the full study (including `ontology`,
      `publication`, `accessions`) or passes them down to child components
      correctly.
- [ ] `params.id` is validated/cast to a number before use in API calls.

### `apps/web/src/app/studies/[id]/StudyDatasetsTable.tsx`
- [ ] The `DatasetRow` interface covers all fields rendered in the table.
- [ ] No hard-coded property access on `ontology` without a null guard.

---

## Datasets

### `apps/web/src/app/datasets/[id]/page.tsx`
- [ ] Both `fetchSamples` and `fetchFeatures` handle API errors and return
      typed arrays rather than `any`.
- [ ] `datasetId` (string from `params.id`) is passed correctly and
      validated before use in fetch URLs.

### `apps/web/src/app/datasets/[id]/DatasetDetailClient.tsx`
- [ ] `SampleRow` and `FeatureRow` interfaces include all fields rendered
      in the tables.
- [ ] Any access to `dataset.ontology.*` (if the full dataset is fetched
      here) uses optional chaining.

### `apps/web/src/app/datasets/[id]/MatrixClient.tsx`
- [ ] `pagination.next_offset` is checked for `null` before issuing the
      next-page request.
- [ ] The component gracefully handles an empty `features`, `samples`, or
      `measurements` array (no `.map()` on `undefined`).

### `apps/web/src/app/datasets/[id]/HeatmapCanvas.tsx`
- [ ] The `measurements` flat array from the matrix API is consumed with
      bounds-checked index arithmetic (`features[i] × samples[j]`).
- [ ] Handles `null` entries in the `measurements` array (sparse matrix)
      without crashing the canvas renderer.

### `apps/web/src/app/datasets/[id]/TimeSeriesChart.tsx`
- [ ] Timepoints are accessed as `timepoints?.[i]` or guarded by a length
      check before rendering the Plotly/Chart.js trace.
- [ ] `time_unit` from the dataset (e.g. `"hours"`, `"days"`) is displayed
      on the axis label and falls back gracefully when absent.

### `apps/web/src/app/datasets/[id]/DatasetDistributionView.tsx`
- [ ] The Plotly dynamic import (`ssr: false`) is in place to prevent
      server-side rendering errors for a browser-only library.
- [ ] Grouping by `timepoint` uses `sample.timepoint_id` (integer) not
      `sample.timepoint` (relation object) — avoid `undefined` when the
      timepoint relation is not eagerly loaded.

### `apps/web/src/app/datasets/[id]/TrajectoryGrid.tsx`
- [ ] `StudyTrajectory.datasets[].trajectory[].timepoint_label` is
      accessed safely — `trajectory?.map(...)`.
- [ ] `normalized_value` and `mean_value` are typed as `number | null` and
      rendered with a null-coalescing fallback (e.g. `?? "–"`).

---

## Discovery / Search

### `apps/web/src/app/DiscoveryEngine.tsx`  _(if present)_
- [ ] Search results from `GET /search` are cast to `StudySummary[]` where
      `StudySummary.ontology` is `Record<string, unknown> | null`.
- [ ] Rendering `ontology.ncbi_taxon_id` uses optional chaining:
      `study.ontology?.ncbi_taxon_id`.
- [ ] Autocomplete suggestions from `GET /search/autocomplete` are typed
      as `{ features: string[]; ontology_terms: { key: string; value: string }[] }`.

---

## Admin / Curation

### `apps/web/src/app/admin/curation/CurationDashboard.tsx`
- [ ] The PATCH `/admin/studies/{id}/ontology` optimistic update correctly
      merges the new ontology object (deep-merge, not shallow assignment).
- [ ] `ontology_completeness` is typed as `number` and rendered as a
      percentage — guard against `NaN` with `Number.isFinite(score)`.
- [ ] Ontology edit form pre-fills `ncbi_taxon_id` as a **number** input
      (not text) to match the API's `int` schema.

---

## Key patterns to enforce across all files

| Pattern | Good ✓ | Bad ✗ |
|---|---|---|
| Optional chaining | `study.ontology?.ncbi_taxon_id` | `study.ontology.ncbi_taxon_id` |
| Nullish coalescing | `value ?? "–"` | `value \|\| "–"` _(falsy check misses 0)_ |
| Type casting | `data.data as StudySummary[]` | `data.data as any` |
| Integer taxon ID | `typeof id === "number"` | `typeof id === "string"` |
| Sparse matrix | `measurements[i] ?? null` | `measurements[i]!` _(non-null assertion)_ |
| Cursor pagination | `nextCursor !== null ? fetch(…cursor) : null` | unconditional next-page fetch |
