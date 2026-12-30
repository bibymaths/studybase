"use client";

import { useMemo } from "react";
import Particles, { ParticlesProvider, useParticlesProvider } from "@tsparticles/react";
import { loadSlim } from "@tsparticles/slim";
import { useTheme } from "next-themes";
import type { ISourceOptions } from "@tsparticles/engine";

/** Loads the particle plugins (tsParticles slim bundle) once, for the provider. */
async function loadPlugins(engine: Parameters<typeof loadSlim>[0]) {
  await loadSlim(engine);
}

export function LandingParticlesBackground() {
  return (
    <ParticlesProvider init={loadPlugins}>
      <ThemedParticles />
    </ParticlesProvider>
  );
}

function ThemedParticles() {
  const { loaded } = useParticlesProvider();
  const { resolvedTheme } = useTheme();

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

  if (!loaded) return null;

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
