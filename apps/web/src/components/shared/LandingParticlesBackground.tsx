"use client";

import { useEffect, useState, useMemo } from "react";
import Particles, { initParticlesEngine } from "@tsparticles/react";
import { loadSlim } from "@tsparticles/slim";
import { useTheme } from "next-themes";
import type { ISourceOptions } from "@tsparticles/engine";

// Module-level guards so the engine is initialised exactly once across all
// mounts (including React Strict Mode's double-mount in development).
// _engineInitPromise is set immediately before the async call so that any
// concurrent mount (e.g. the second Strict Mode mount) awaits the same promise
// rather than calling initParticlesEngine a second time.
let _engineReady = false;
let _engineInitPromise: Promise<void> | null = null;

export function LandingParticlesBackground() {
  const [engineReady, setEngineReady] = useState(_engineReady);
  const { resolvedTheme } = useTheme();

  useEffect(() => {
    // Already done — just sync local state in case this instance mounted after
    // a sibling already completed initialisation.
    if (_engineReady) {
      setEngineReady(true);
      return;
    }

    let cancelled = false;

    if (!_engineInitPromise) {
      _engineInitPromise = initParticlesEngine(async (engine) => {
        await loadSlim(engine);
      });
    }

    _engineInitPromise
      .then(() => {
        if (cancelled) return;
        _engineReady = true;
        setEngineReady(true);
      })
      .catch((error) => {
        // Prevent unhandled promise rejections if the engine fails to load.
        console.error("Failed to initialise particles engine:", error);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const isDark = resolvedTheme === "dark";

  // Theme-matched particle config:
  //   – particle dots: indigo-500 (#6366f1) light / indigo-400 (#818cf8) dark
  //   – edge (link) color: near-black gray in light mode, near-white gray in dark
  //   – 250 particles for good coverage; link opacity 0.3, width 1
  //   – hover-grab; click-push adds 2 particles
  const options: ISourceOptions = useMemo(
    () => ({
      detectRetina: true,
      fpsLimit: 60,
      background: { color: { value: "transparent" } },
      particles: {
        number: {
          value: 250,
          density: { enable: true, area: 900 },
        },
        color: { value: isDark ? "#818cf8" : "#6366f1" },
        links: {
          enable: true,
          distance: 130,
          // Dark: near-white (#cbd5e1 slate-300); Light: near-black (#374151 gray-700)
          color: isDark ? "#cbd5e1" : "#374151",
          opacity: 0.3,
          width: 1,
        },
        shape: { type: "circle" },
        opacity: { value: isDark ? 0.5 : 0.35 },
        size: { value: { min: 1.5, max: 3 } },
        move: {
          enable: true,
          speed: 1.2,
          direction: "none",
          random: true,
          straight: false,
          outModes: { default: "out" },
        },
      },
      interactivity: {
        // Detect on the window so the canvas itself does not swallow pointer
        // events intended for foreground buttons/links.
        detectsOn: "window",
        events: {
          onHover: { enable: true, mode: "grab" },
          onClick: { enable: true, mode: "push" },
          resize: { enable: true },
        },
        modes: {
          grab: { distance: 140, links: { opacity: 0.45 } },
          push: { quantity: 2 },
        },
      },
    }),
    [isDark]
  );

  if (!engineReady) return null;

  return (
    <Particles
      id="tsparticles"
      // pointer-events:none lets all mouse/touch events pass through to the
      // content layer above.  The window-level interactivity above still reads
      // cursor position for the grab effect.
      className="absolute inset-0 h-full w-full [&>canvas]:pointer-events-none"
      options={options}
    />
  );
}
