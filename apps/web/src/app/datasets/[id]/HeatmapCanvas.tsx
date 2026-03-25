'use client';

import { useCallback, useEffect, useRef, useState } from 'react';

// ── Layout constants ──────────────────────────────────────────────────────────
/** Width of each sample column (px). */
const CELL_W = 8;
/** Height of each feature row (px). */
const CELL_H = 16;
/** Left gutter reserved for feature name labels (px). */
const LABEL_W = 140;
/** Top gutter reserved for rotated sample name labels (px). */
const HEADER_H = 80;
/** Visible canvas / viewport height (px). */
const VIEW_H = 480;
/** Number of features requested per API page. Capped at API max of 500. */
const PAGE_SIZE = 500;
/** Start fetching the next page when this many rows remain before the loaded
 *  boundary.  Keeps scrolling smooth. */
const PREFETCH_ROWS = 60;
/** Rotation angle (radians) for sample name labels in the column header. */
const LABEL_ROTATION_ANGLE = -Math.PI / 2.5;
/** Horizontal distance (px) to offset tooltip from the cursor. */
const TOOLTIP_OFFSET_X = 14;
/** Vertical distance (px) to offset tooltip above the cursor. */
const TOOLTIP_OFFSET_Y = -12;

// ── API types ─────────────────────────────────────────────────────────────────
interface MatrixFeature {
  id: number;
  name: string;
  feature_type: string;
}

interface MatrixSample {
  id: number;
  name: string;
  timepoint_id: number | null;
}

interface MatrixResponse {
  dataset_id: number;
  features: MatrixFeature[];
  samples: MatrixSample[];
  /** Flat 1-D, feature-major: measurements[i * n_samples + j] */
  measurements: (number | null)[];
  pagination: {
    limit: number;
    offset: number;
    total_features: number;
    next_offset: number | null;
  };
}

// ── Color scale (Blue → White → Red) ─────────────────────────────────────────
/**
 * Maps a normalised value t ∈ [0, 1] to a CSS rgb() string using a
 * diverging blue-white-red colour scale.
 */
function cellColor(t: number): string {
  // Clamp
  const s = Math.max(0, Math.min(1, t));
  let r: number, g: number, b: number;
  if (s <= 0.5) {
    const u = s * 2; // 0→1
    r = Math.round(49 + 206 * u);  // 49→255
    g = Math.round(54 + 201 * u);  // 54→255
    b = Math.round(149 + 106 * u); // 149→255
  } else {
    const u = (s - 0.5) * 2; // 0→1
    r = 255;
    g = Math.round(255 - 255 * u); // 255→0
    b = Math.round(255 - 217 * u); // 255→38
  }
  return `rgb(${r},${g},${b})`;
}

// ── Tooltip ───────────────────────────────────────────────────────────────────
interface TooltipInfo {
  /** Viewport X (for fixed positioning). */
  x: number;
  /** Viewport Y (for fixed positioning). */
  y: number;
  feature: string;
  sample: string;
  value: number | null;
}

// ── Component ─────────────────────────────────────────────────────────────────
interface HeatmapCanvasProps {
  datasetId: string;
}

/**
 * Renders a feature × sample expression heatmap entirely on a <canvas>
 * element, supporting up to 10 000 features × 100 samples without touching
 * the DOM once per cell.
 *
 * Key design decisions
 * --------------------
 * - **Virtual scroll**: a fixed-height overflow container holds a "ghost"
 *   spacer div whose height equals `total_features * CELL_H + HEADER_H`.
 *   The canvas is `position:sticky; top:0` so it stays visible while the
 *   scroll thumb moves over the full virtual height.  On every scroll event
 *   the canvas is repainted to show the appropriate row slice.
 * - **Progressive loading**: data is fetched 500 features at a time via the
 *   paginated `/datasets/{id}/matrix` endpoint.  Prefetching starts when the
 *   scroll position is within `PREFETCH_ROWS` of the loaded boundary.
 * - **Ref-based data buffers**: feature / measurement / sample arrays are
 *   stored in refs to avoid stale-closure issues in the canvas draw and scroll
 *   callbacks (which run inside `requestAnimationFrame`).
 */
export default function HeatmapCanvas({ datasetId }: HeatmapCanvasProps) {
  // ── Ref-based data buffers (no React re-render on update) ──────────────────
  const featuresRef = useRef<MatrixFeature[]>([]);
  const samplesRef = useRef<MatrixSample[]>([]);
  /** Flat feature-major measurements buffer: meas[i * nSamples + j]. */
  const measRef = useRef<(number | null)[]>([]);

  // ── React state (drives layout / UI text) ─────────────────────────────────
  const [nSamples, setNSamples] = useState(0);
  const [loadedCount, setLoadedCount] = useState(0);
  const [totalFeatures, setTotalFeatures] = useState(0);
  const [loading, setLoading] = useState(false);
  const [initialized, setInitialized] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tooltip, setTooltip] = useState<TooltipInfo | null>(null);
  /** Min/max of the currently loaded measurements (for legend labels). */
  const [legendBounds, setLegendBounds] = useState({ min: 0, max: 1 });

  // ── DOM refs ───────────────────────────────────────────────────────────────
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const legendCanvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // ── Fetch-state refs (stable across renders, safe in rAF callbacks) ────────
  const loadingRef = useRef(false);
  const nextOffsetRef = useRef<number | null>(null);
  /** Pending rAF handle; used to coalesce scroll-driven repaints. */
  const rafIdRef = useRef<number>(0);
  /** Cached global min/max of all loaded measurements; updated incrementally. */
  const gMinRef = useRef<number>(Infinity);
  const gMaxRef = useRef<number>(-Infinity);

  // ── Canvas drawing ─────────────────────────────────────────────────────────
  const drawCanvas = useCallback(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const features = featuresRef.current;
    const samples = samplesRef.current;
    const meas = measRef.current;
    const nSamp = samples.length;

    if (!features.length || !nSamp) return;

    const scroll = container.scrollTop;
    const W = canvas.width;
    const H = canvas.height;

    // ── Compute global min / max for colour normalisation ──────────────────
    // Read from refs – updated incrementally in fetchPage, O(1) here.
    let gMin = gMinRef.current;
    let gMax = gMaxRef.current;
    if (!isFinite(gMin)) { gMin = 0; gMax = 1; }
    const range = gMax - gMin || 1;

    // ── Clear ──────────────────────────────────────────────────────────────
    ctx.fillStyle = '#f9fafb';
    ctx.fillRect(0, 0, W, H);

    // ── Visible row range ──────────────────────────────────────────────────
    const startRow = Math.max(0, Math.floor(scroll / CELL_H));
    const endRow = Math.min(features.length, Math.ceil((scroll + VIEW_H) / CELL_H));

    // ── Feature rows ───────────────────────────────────────────────────────
    for (let i = startRow; i < endRow; i++) {
      const y = (i * CELL_H - scroll) + HEADER_H;

      // Feature name label
      ctx.fillStyle = '#374151';
      ctx.font = '10px system-ui, sans-serif';
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      const raw = features[i].name;
      const label = raw.length > 18 ? `${raw.slice(0, 16)}…` : raw;
      ctx.fillText(label, LABEL_W - 4, y + CELL_H / 2);

      // Coloured cells
      for (let j = 0; j < nSamp; j++) {
        const v = meas[i * nSamp + j];
        ctx.fillStyle = v === null ? '#e5e7eb' : cellColor((v - gMin) / range);
        ctx.fillRect(LABEL_W + j * CELL_W, y, CELL_W - 1, CELL_H - 1);
      }
    }

    // ── Sticky header (redrawn on top so it stays visible while scrolling) ─
    ctx.fillStyle = '#f9fafb';
    ctx.fillRect(0, 0, W, HEADER_H);

    // Divider lines
    ctx.strokeStyle = '#d1d5db';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, HEADER_H - 0.5);
    ctx.lineTo(W, HEADER_H - 0.5);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(LABEL_W - 0.5, 0);
    ctx.lineTo(LABEL_W - 0.5, H);
    ctx.stroke();

    // "Feature" column header label
    ctx.fillStyle = '#6b7280';
    ctx.font = 'bold 10px system-ui, sans-serif';
    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';
    ctx.fillText('Feature', LABEL_W - 4, HEADER_H / 2);

    // Rotated sample name labels
    ctx.font = '10px system-ui, sans-serif';
    ctx.fillStyle = '#374151';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    for (let j = 0; j < nSamp; j++) {
      const cx = LABEL_W + j * CELL_W + CELL_W / 2;
      const name = samples[j]?.name ?? `S${j}`;
      const sLabel = name.length > 12 ? `${name.slice(0, 10)}…` : name;
      ctx.save();
      ctx.translate(cx, HEADER_H - 8);
      ctx.rotate(LABEL_ROTATION_ANGLE);
      ctx.fillText(sLabel, 0, 0);
      ctx.restore();
    }
  }, []); // no deps – reads only from refs

  // ── Data fetching ──────────────────────────────────────────────────────────
  const fetchPage = useCallback(
    async (offset: number) => {
      if (loadingRef.current) return;
      loadingRef.current = true;
      setLoading(true);
      setError(null);

      try {
        const url =
          `/api/matrix-proxy?datasetId=${encodeURIComponent(datasetId)}` +
          `&limit=${PAGE_SIZE}&offset=${offset}`;
        const res = await fetch(url);
        if (!res.ok) {
          const body = (await res.json().catch(() => ({}))) as Record<
            string,
            unknown
          >;
          throw new Error(
            String(body.detail ?? body.error ?? 'Failed to load matrix data'),
          );
        }
        const data: MatrixResponse = await res.json();

        if (offset === 0) {
          // First page: initialise all buffers
          featuresRef.current = data.features;
          samplesRef.current = data.samples;
          measRef.current = data.measurements;
          setNSamples(data.samples.length);
          setInitialized(true);
        } else {
          // Subsequent pages: append to existing buffers in-place to avoid
          // O(n²) array copying on every page.
          for (const f of data.features) featuresRef.current.push(f);
          for (const v of data.measurements) measRef.current.push(v);
        }

        // Incrementally update global min/max – O(page_size), not O(total).
        let boundsChanged = false;
        for (const v of data.measurements) {
          if (v !== null) {
            if (v < gMinRef.current) { gMinRef.current = v; boundsChanged = true; }
            if (v > gMaxRef.current) { gMaxRef.current = v; boundsChanged = true; }
          }
        }
        if (boundsChanged || offset === 0) {
          const safeMin = isFinite(gMinRef.current) ? gMinRef.current : 0;
          const safeMax = isFinite(gMaxRef.current) ? gMaxRef.current : 1;
          setLegendBounds({ min: safeMin, max: safeMax });
        }

        setLoadedCount(featuresRef.current.length);
        setTotalFeatures(data.pagination.total_features);
        nextOffsetRef.current = data.pagination.next_offset;

        // Repaint with new data (coalesced via rafIdRef)
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = requestAnimationFrame(drawCanvas);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unknown error');
      } finally {
        loadingRef.current = false;
        setLoading(false);
      }
    },
    [datasetId, drawCanvas],
  );

  // ── Initial data load – reset on datasetId change ─────────────────────────
  useEffect(() => {
    featuresRef.current = [];
    samplesRef.current = [];
    measRef.current = [];
    loadingRef.current = false;
    nextOffsetRef.current = null;
    gMinRef.current = Infinity;
    gMaxRef.current = -Infinity;
    cancelAnimationFrame(rafIdRef.current);
    setInitialized(false);
    setNSamples(0);
    setLoadedCount(0);
    setTotalFeatures(0);
    setError(null);
    fetchPage(0);
  }, [fetchPage]);

  // ── Scroll handler: repaint + progressive prefetch ─────────────────────────
  const handleScroll = useCallback(() => {
    // Coalesce rapid scroll events – only one rAF draw per frame.
    cancelAnimationFrame(rafIdRef.current);
    rafIdRef.current = requestAnimationFrame(drawCanvas);

    const container = containerRef.current;
    if (!container) return;
    const scroll = container.scrollTop;
    const visibleEnd = Math.ceil((scroll + VIEW_H) / CELL_H);
    const loadedRows = featuresRef.current.length;

    if (
      visibleEnd + PREFETCH_ROWS >= loadedRows &&
      nextOffsetRef.current !== null &&
      !loadingRef.current
    ) {
      fetchPage(nextOffsetRef.current);
    }
  }, [drawCanvas, fetchPage]);

  // ── Hover tooltip ──────────────────────────────────────────────────────────
  const handleMouseMove = useCallback(
    (e: React.MouseEvent<HTMLCanvasElement>) => {
      const canvas = canvasRef.current;
      const container = containerRef.current;
      if (!canvas || !container) return;
      const rect = canvas.getBoundingClientRect();
      const cx = e.clientX - rect.left;
      const cy = e.clientY - rect.top;

      if (cx < LABEL_W || cy < HEADER_H) {
        setTooltip(null);
        return;
      }

      const j = Math.floor((cx - LABEL_W) / CELL_W);
      const i = Math.floor((cy - HEADER_H + container.scrollTop) / CELL_H);

      const features = featuresRef.current;
      const samples = samplesRef.current;
      const meas = measRef.current;
      const nSamp = samples.length;

      if (i < 0 || i >= features.length || j < 0 || j >= nSamp) {
        setTooltip(null);
        return;
      }

      setTooltip({
        x: e.clientX,
        y: e.clientY,
        feature: features[i].name,
        sample: samples[j]?.name ?? `Sample ${j}`,
        value: meas[i * nSamp + j],
      });
    },
    [],
  );

  const handleMouseLeave = useCallback(() => setTooltip(null), []);

  // ── Legend canvas (drawn once after initialization) ────────────────────────
  useEffect(() => {
    const canvas = legendCanvasRef.current;
    if (!canvas || !initialized) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const W = canvas.width;
    for (let x = 0; x < W; x++) {
      const divisor = W > 1 ? W - 1 : 1;
      ctx.fillStyle = cellColor(x / divisor);
      ctx.fillRect(x, 0, 1, canvas.height);
    }
  }, [initialized]);

  // ── CSV export (loaded features only) ─────────────────────────────────────

  /**
   * Wraps a CSV field in double-quotes if it contains a comma, double-quote,
   * or newline.  Any embedded double-quotes are escaped as `""`.
   */
  function csvEscape(value: string): string {
    if (/[",\r\n]/.test(value)) {
      return `"${value.replace(/"/g, '""')}"`;
    }
    return value;
  }

  const handleExportCsv = useCallback(() => {
    const features = featuresRef.current;
    const samples = samplesRef.current;
    const meas = measRef.current;
    if (!features.length || !samples.length) return;

    const nSamp = samples.length;
    const header = ['feature', ...samples.map((s) => s.name)].map(csvEscape).join(',');
    const rows = features.map((f, i) => {
      const vals = meas
        .slice(i * nSamp, (i + 1) * nSamp)
        .map((v) => (v === null ? '' : String(v)));
      return [csvEscape(f.name), ...vals].join(',');
    });
    // Use CRLF line endings for maximum spreadsheet compatibility.
    const csv = [header, ...rows].join('\r\n');

    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `matrix_dataset_${datasetId}.csv`;
    anchor.click();
    // Defer revocation by one tick so the browser has time to begin the download.
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }, [datasetId]);

  // ── Derived layout values ──────────────────────────────────────────────────
  const canvasWidth = Math.max(LABEL_W + nSamples * CELL_W, 200);
  const virtualHeight = Math.max(totalFeatures, loadedCount) * CELL_H + HEADER_H;

  // ── Early-return states ────────────────────────────────────────────────────
  if (error) {
    return (
      <div className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {error}
      </div>
    );
  }

  if (!initialized && loading) {
    return (
      <div className="flex h-64 items-center justify-center text-sm text-gray-500">
        Loading heatmap…
      </div>
    );
  }

  if (initialized && loadedCount === 0) {
    return (
      <div className="p-4 text-sm text-gray-500">
        No matrix data available for this dataset.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* ── Stats / toolbar ──────────────────────────────────────────────── */}
      <div className="flex flex-wrap items-center gap-3 text-sm text-gray-600">
        <span>
          <strong>{loadedCount.toLocaleString()}</strong>
          {totalFeatures > loadedCount
            ? ` / ${totalFeatures.toLocaleString()}`
            : ''}{' '}
          features · <strong>{nSamples}</strong> samples
        </span>
        {loading && (
          <span className="text-xs text-gray-400">Loading more…</span>
        )}
        <button
          onClick={handleExportCsv}
          disabled={loadedCount === 0}
          className="ml-auto rounded-md border border-gray-300 bg-white px-3 py-1 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Export CSV
        </button>
      </div>

      {/* ── Colour legend ─────────────────────────────────────────────────── */}
      {initialized && (
        <div className="flex items-center gap-2 text-xs text-gray-500">
          <span className="font-mono">{legendBounds.min.toFixed(2)}</span>
          <canvas
            ref={legendCanvasRef}
            width={160}
            height={12}
            className="rounded border border-gray-200"
            aria-label="Expression colour scale: blue (low) to red (high)"
          />
          <span className="font-mono">{legendBounds.max.toFixed(2)}</span>
          <span className="ml-1 text-gray-400">expression</span>
        </div>
      )}

      {/* ── Heatmap scroll container ──────────────────────────────────────── */}
      {initialized && (
        <div
          ref={containerRef}
          onScroll={handleScroll}
          className="overflow-auto rounded-md border border-gray-200 bg-gray-50 shadow-sm"
          style={{ height: VIEW_H }}
          role="img"
          aria-label="Expression matrix heatmap"
        >
          {/*
           * Ghost spacer: gives the scrollbar the correct virtual height.
           * The canvas sits inside it with position:sticky so it remains
           * pinned to the top of the viewport as the user scrolls.
           */}
          <div
            style={{
              height: virtualHeight,
              width: canvasWidth,
              position: 'relative',
            }}
          >
            <canvas
              ref={canvasRef}
              width={canvasWidth}
              height={VIEW_H}
              style={{ position: 'sticky', top: 0, display: 'block' }}
              onMouseMove={handleMouseMove}
              onMouseLeave={handleMouseLeave}
            />
          </div>
        </div>
      )}

      {/* ── Hover tooltip (fixed to viewport, pointer-events: none) ──────── */}
      {tooltip && (
        <div
          className="pointer-events-none fixed z-50 rounded-lg border border-gray-200 bg-white px-3 py-2 text-xs shadow-lg"
          style={{ left: tooltip.x + TOOLTIP_OFFSET_X, top: tooltip.y + TOOLTIP_OFFSET_Y }}
        >
          <div className="font-semibold text-gray-800">{tooltip.feature}</div>
          <div className="text-gray-500">{tooltip.sample}</div>
          <div className="mt-1 font-mono text-gray-700">
            {tooltip.value === null ? '—' : tooltip.value.toFixed(4)}
          </div>
        </div>
      )}
    </div>
  );
}
