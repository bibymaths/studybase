'use client';

import { useEffect, useRef, useState, useCallback } from 'react';

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------
const GROUND_Y = 12; // px from bottom kept clear for ground strip
const DINO_WIDTH = 44;
const DINO_HEIGHT = 47;
const OBSTACLE_WIDTH = 17;
const OBSTACLE_HEIGHT = 35;
const JUMP_HEIGHT = 60; // px upward
const JUMP_DURATION = 500; // ms for the full jump arc
const OBSTACLE_DURATION = 1500; // ms for obstacle to cross the field
const SCORE_TICK_MS = 50; // ms between score increments (20 fps)
const DEFAULT_CONTAINER_WIDTH = 600; // fallback before first ResizeObserver measurement

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
type GameState = 'idle' | 'running' | 'gameover';

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
export default function ErrorDinoGame() {
  const [gameState, setGameState] = useState<GameState>('idle');
  const [score, setScore] = useState(0);

  const gameStateRef = useRef<GameState>('idle');
  const isJumpingRef = useRef(false);
  const dinoYRef = useRef(0); // negative = upward (px)
  const obstacleXRef = useRef(0); // px from left edge of container
  const scoreRef = useRef(0);
  const animFrameRef = useRef<number>(0);
  const obstacleStartRef = useRef<number>(0);
  const jumpStartRef = useRef<number>(0);
  const lastScoreTickRef = useRef<number>(0);
  const containerWidthRef = useRef(DEFAULT_CONTAINER_WIDTH); // updated from ResizeObserver

  // DOM refs for direct style manipulation (avoids per-frame React re-renders)
  const gameAreaRef = useRef<HTMLDivElement>(null);
  const dinoRef = useRef<HTMLDivElement>(null);
  const obstacleRef = useRef<HTMLDivElement>(null);

  // ── Measure container width ───────────────────────────────────────────────
  useEffect(() => {
    const el = gameAreaRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width;
      if (w) containerWidthRef.current = w;
    });
    ro.observe(el);
    // Initial measurement
    containerWidthRef.current = el.getBoundingClientRect().width || DEFAULT_CONTAINER_WIDTH;
    return () => ro.disconnect();
  }, []);

  // ── Game loop ─────────────────────────────────────────────────────────────
  const gameLoop = useCallback((timestamp: number) => {
    if (gameStateRef.current !== 'running') return;

    const containerWidth = containerWidthRef.current;

    // -- Obstacle position (driven directly via DOM style) --
    const obstacleElapsed = timestamp - obstacleStartRef.current;
    const progress = obstacleElapsed / OBSTACLE_DURATION;
    const newObstacleX = containerWidth + 50 - progress * (containerWidth + 150);
    obstacleXRef.current = newObstacleX;
    if (obstacleRef.current) {
      obstacleRef.current.style.left = `${newObstacleX}px`;
    }

    // Reset obstacle when it exits left edge
    if (newObstacleX < -OBSTACLE_WIDTH - 20) {
      obstacleStartRef.current = timestamp;
    }

    // -- Jump arc (sin curve, driven directly via DOM style) --
    if (isJumpingRef.current) {
      const jumpElapsed = timestamp - jumpStartRef.current;
      const t = Math.min(jumpElapsed / JUMP_DURATION, 1);
      const jumpY = -Math.sin(t * Math.PI) * JUMP_HEIGHT;
      dinoYRef.current = jumpY;
      if (dinoRef.current) {
        dinoRef.current.style.transform = `translateY(${jumpY}px)`;
      }
      if (t >= 1) {
        isJumpingRef.current = false;
        dinoYRef.current = 0;
        if (dinoRef.current) dinoRef.current.style.transform = 'translateY(0px)';
      }
    }

    // -- Score (React state update at low frequency) --
    if (timestamp - lastScoreTickRef.current > SCORE_TICK_MS) {
      lastScoreTickRef.current = timestamp;
      scoreRef.current += 1;
      setScore(scoreRef.current);
    }

    // -- Collision detection --
    const dinoLeft = containerWidth / 2 - DINO_WIDTH / 2;
    const dinoRight = dinoLeft + DINO_WIDTH - 6; // 6px tolerance
    const dinoBottom = GROUND_Y + DINO_HEIGHT;
    // dinoYRef is negative when jumping → subtracting raises the top bound
    const dinoTop = dinoBottom - DINO_HEIGHT - dinoYRef.current;

    const obstacleLeft = newObstacleX - 4; // 4px tolerance
    const obstacleRight = newObstacleX + OBSTACLE_WIDTH;
    const obstacleBottom = GROUND_Y + OBSTACLE_HEIGHT;
    const obstacleTop = GROUND_Y;

    const overlapX = dinoRight > obstacleLeft && dinoLeft < obstacleRight;
    const overlapY = dinoTop < obstacleBottom && dinoBottom > obstacleTop;

    if (overlapX && overlapY) {
      cancelAnimationFrame(animFrameRef.current);
      setGameState('gameover');
      gameStateRef.current = 'gameover';
      return;
    }

    animFrameRef.current = requestAnimationFrame(gameLoop);
  }, []);

  // ── Start game ────────────────────────────────────────────────────────────
  const startGame = useCallback(() => {
    // Reset refs
    scoreRef.current = 0;
    isJumpingRef.current = false;
    dinoYRef.current = 0;
    obstacleXRef.current = containerWidthRef.current + 50;

    // Reset DOM
    if (dinoRef.current) dinoRef.current.style.transform = 'translateY(0px)';
    if (obstacleRef.current) {
      obstacleRef.current.style.left = `${containerWidthRef.current + 50}px`;
    }

    // Reset React state (low-frequency)
    setScore(0);
    setGameState('running');
    gameStateRef.current = 'running';

    cancelAnimationFrame(animFrameRef.current);
    animFrameRef.current = requestAnimationFrame((ts) => {
      obstacleStartRef.current = ts;
      lastScoreTickRef.current = ts;
      animFrameRef.current = requestAnimationFrame(gameLoop);
    });

    gameAreaRef.current?.focus();
  }, [gameLoop]);

  // ── Jump ─────────────────────────────────────────────────────────────────
  const jump = useCallback(() => {
    if (gameStateRef.current !== 'running' || isJumpingRef.current) return;
    isJumpingRef.current = true;
    jumpStartRef.current = performance.now();
  }, []);

  // ── Keyboard handler ─────────────────────────────────────────────────────
  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLDivElement>) => {
      if (e.key === 'ArrowUp' || e.key === ' ') {
        e.preventDefault();
        if (gameStateRef.current === 'idle' || gameStateRef.current === 'gameover') {
          startGame();
        } else {
          jump();
        }
      }
    },
    [startGame, jump],
  );

  // ── Click / tap ───────────────────────────────────────────────────────────
  const handleClick = useCallback(() => {
    if (gameStateRef.current === 'idle' || gameStateRef.current === 'gameover') {
      startGame();
    } else {
      jump();
    }
  }, [startGame, jump]);

  // Cleanup on unmount
  useEffect(() => {
    return () => cancelAnimationFrame(animFrameRef.current);
  }, []);

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div className="mt-6 select-none">
      <p className="text-sm text-center text-gray-500 dark:text-gray-400 mb-2">
        {gameState === 'idle' && 'Play while this is fixed — click or press ↑ to start'}
        {gameState === 'running' && `Score: ${score}`}
        {gameState === 'gameover' && `Game over! Score: ${score} — click or press ↑ to restart`}
      </p>

      {/* Game area */}
      <div
        ref={gameAreaRef}
        role="application"
        aria-label="Dino mini-game. Click or press up arrow to jump."
        tabIndex={0}
        onClick={handleClick}
        onKeyDown={handleKeyDown}
        className="dino-loader focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 rounded cursor-pointer"
      >
        {/* Ground strip */}
        <div className="dino-ground" />

        {/* Dino */}
        <div
          ref={dinoRef}
          className="dino-runner"
          style={{
            transform: 'translateY(0px)',
            animationPlayState: gameState === 'running' ? 'running' : 'paused',
          }}
          aria-hidden="true"
        />

        {/* Obstacle — only show while running or gameover */}
        {gameState !== 'idle' && (
          <div
            ref={obstacleRef}
            className="dino-obstacle"
            style={{
              left: containerWidthRef.current + 50,
              right: 'auto',
              animationName: 'none', // position driven by JS
            }}
            aria-hidden="true"
          />
        )}

        {/* Overlay prompts */}
        {gameState === 'idle' && (
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <span className="text-xs text-gray-400 dark:text-gray-500">Click or ↑ to start</span>
          </div>
        )}
        {gameState === 'gameover' && (
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <span className="text-xs font-semibold text-red-500">Game Over — restart?</span>
          </div>
        )}
      </div>
    </div>
  );
}
