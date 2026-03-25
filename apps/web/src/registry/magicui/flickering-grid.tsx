"use client";

import { useEffect, useRef, useCallback } from "react";

interface FlickeringGridProps {
  squareSize?: number;
  gridGap?: number;
  flickerChance?: number;
  color?: string;
  width?: number;
  height?: number;
  className?: string;
  maxOpacity?: number;
}

export function FlickeringGrid({
  squareSize = 4,
  gridGap = 6,
  flickerChance = 0.3,
  color = "rgb(0, 200, 255)",
  width,
  height,
  className,
  maxOpacity = 0.3,
}: FlickeringGridProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationRef = useRef<number>(0);

  const setupCanvas = useCallback(
    (canvas: HTMLCanvasElement) => {
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;

      const dpr = window.devicePixelRatio || 1;
      const w = width ?? canvas.offsetWidth;
      const h = height ?? canvas.offsetHeight;

      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.scale(dpr, dpr);

      const cols = Math.floor(w / (squareSize + gridGap));
      const rows = Math.floor(h / (squareSize + gridGap));

      const opacities = Array.from({ length: cols * rows }, () =>
        Math.random() * maxOpacity
      );

      return { ctx, w, h, cols, rows, opacities };
    },
    [squareSize, gridGap, maxOpacity, width, height]
  );

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    // Precompute the RGBA base string once to avoid per-cell string operations
    // in the inner draw loop (e.g. "rgba(99, 102, 241, " )
    const rgbaBase = color.replace("rgb(", "rgba(").replace(")", ", ");

    function start() {
      if (!canvas) return;
      if (animationRef.current) {
        cancelAnimationFrame(animationRef.current);
      }

      const state = setupCanvas(canvas);
      if (!state) return;

      const { ctx, w, h, cols, rows, opacities } = state;

      const animate = () => {
        ctx.clearRect(0, 0, w, h);

        for (let i = 0; i < cols; i++) {
          for (let j = 0; j < rows; j++) {
            const idx = i * rows + j;
            if (Math.random() < flickerChance) {
              opacities[idx] = Math.random() * maxOpacity;
            }
            ctx.fillStyle = rgbaBase + opacities[idx] + ")";
            ctx.fillRect(
              i * (squareSize + gridGap),
              j * (squareSize + gridGap),
              squareSize,
              squareSize
            );
          }
        }

        animationRef.current = requestAnimationFrame(animate);
      };

      animate();
    }

    start();

    // Re-initialise canvas whenever the container is resized
    const observer = new ResizeObserver(() => start());
    observer.observe(canvas);

    return () => {
      if (animationRef.current) {
        cancelAnimationFrame(animationRef.current);
      }
      observer.disconnect();
    };
  }, [setupCanvas, flickerChance, color, squareSize, gridGap, maxOpacity]);

  return (
    <canvas
      ref={canvasRef}
      className={className}
      style={{ width: width ?? "100%", height: height ?? "100%" }}
    />
  );
}
