'use client';

import { useEffect, useRef, useState, useCallback } from 'react';

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------
const GROUND_Y = 12; // px from bottom kept clear for ground strip
const DINO_LEFT = '50%'; // horizontal centre of container
const DINO_WIDTH = 44;
const DINO_HEIGHT = 47;
const OBSTACLE_WIDTH = 17;
const OBSTACLE_HEIGHT = 35;
const JUMP_HEIGHT = 60; // px upward
const JUMP_DURATION = 500; // ms for the full jump arc
const OBSTACLE_DURATION = 1500; // ms for obstacle to cross the field
const TICK_INTERVAL = 50; // ms per collision-check tick (20 fps)
const CONTAINER_WIDTH = 600; // matches .dino-loader max-width

// Base64 sprite images (same as spec)
const DINO_SPRITE =
  'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAQgAAAAvAgMAAABiRrxWAAAADFBMVEX///9TU1P39/f///+TS9URAAAAAXRSTlMAQObYZgAAAPpJREFUeF7d0jFKRkEMhdGLMM307itNLALyVmHvJuzTDMjdn72E95PGFEZSmeoU4YMMgxhskvQec8YSVFX1NhGcS5ywtbmC8khcZeKq+ZWJ4F8Sr2+ZCErjkJFEfcjAc/6/BMlfcz6xHdhRthYzIZhIHMcTVY1scUUiAphK8CMSPUbieTBhvD9Lj0vyV4wklEGzHpciKGOJoBp7XDcFs4kWxxM7Ey3iZ8JbzASAvMS7XLOJHTTvEkEZSeQl7DMuwVyCasqK5+XzQRYLUJlMbPXjFcn3m8eKBSjWZMJwvGIOvViAzCbUj1VEDoqFOEQGE3SyInJQLOQMJL4B7enP1UbLXJQAAAAASUVORK5CYII=';

const OBSTACLE_SPRITE =
  'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGYAAAAjCAMAAABRlI+PAAAADFBMVEX////////39/dTU1PhglcSAAAAAXRSTlMAQObYZgAAAPNJREFUeF7tlkEKwzAMBLXr//+5iQhU7gRRQkyhZI+DhwH74jhmO+oIJBVwURljuAXagG5QqkSgBLqg3JnxJ1Cb8SmQ3o6gpO85owGlOB4m2BNKJ11BSd01owGlOHkcIAuHkz6UNpPKgozPM54dADHjJuNhZiJxdQCQgZJeBczgCAAy3yhPJvcnmdC9mZwBIsQMFV5AkzHBNknFgcKM+oyDIFcfCAoy03m+jSMIcmoVZkKqSjr1fghyahRmoKRUHYLiSI1SMlCq5CDgX6BXmKkfn+oQ0KEyyrzoy8GbXJ9xrM/YjhUZgl9nnsyTCe9rgSRdV15CwRcIEu8GGQAAAABJRU5ErkJggg==';

const GROUND_SPRITE =
  'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAABLAAAAAMAgMAAAAPCKxBAAAABlBMVEX///9TU1NYzE1OAAAAAXRSTlMAQObYZgAAALJJREFUeF7t1EEKAyEMhtEvMNm7sPfJEVyY+1+ltLgYAsrQCtWhbxEhQvgxIJtSZypxa/WGshgzKdbq/UihMFMlt3o/CspEYoihIMaAb6mCvM6C+BTAeyo+wN4yykV/6pVfkdLpVyI1hh7GJ6QunUoLEQlQglNP2nkQkeF8+ei9cLxMue1qxVRfk1Ej0s6AEGWfVOk0QUtnK5Xo0Lac6wpdtnQqB6VxomPaz+dgF1PaqqmeWJlz1jYUaSIAAAAASUVORK5CYII=';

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
  const [isJumping, setIsJumping] = useState(false);
  const [dinoY, setDinoY] = useState(0); // px translateY (negative = up)
  const [obstacleX, setObstacleX] = useState(CONTAINER_WIDTH + 50); // start off-screen right

  const gameStateRef = useRef<GameState>('idle');
  const isJumpingRef = useRef(false);
  const dinoYRef = useRef(0);
  const obstacleXRef = useRef(CONTAINER_WIDTH + 50);
  const scoreRef = useRef(0);
  const animFrameRef = useRef<number>(0);
  const obstacleStartRef = useRef<number>(0);
  const jumpStartRef = useRef<number>(0);
  const lastScoreTickRef = useRef<number>(0);
  const gameAreaRef = useRef<HTMLDivElement>(null);

  // Keep refs in sync with state (to avoid stale closures in rAF callback)
  useEffect(() => { gameStateRef.current = gameState; }, [gameState]);
  useEffect(() => { isJumpingRef.current = isJumping; }, [isJumping]);
  useEffect(() => { dinoYRef.current = dinoY; }, [dinoY]);
  useEffect(() => { obstacleXRef.current = obstacleX; }, [obstacleX]);

  // ── Game loop ─────────────────────────────────────────────────────────────
  const gameLoop = useCallback((timestamp: number) => {
    if (gameStateRef.current !== 'running') return;

    // -- Obstacle position --
    const obstacleElapsed = timestamp - obstacleStartRef.current;
    const progress = obstacleElapsed / OBSTACLE_DURATION;
    // Map 0→1 to full container width + some offscreen padding
    const newObstacleX = CONTAINER_WIDTH + 50 - progress * (CONTAINER_WIDTH + 150);
    obstacleXRef.current = newObstacleX;
    setObstacleX(newObstacleX);

    // Reset obstacle when it goes off-screen left
    if (newObstacleX < -OBSTACLE_WIDTH - 20) {
      obstacleStartRef.current = timestamp;
    }

    // -- Jump arc (ease in/out) --
    if (isJumpingRef.current) {
      const jumpElapsed = timestamp - jumpStartRef.current;
      const t = Math.min(jumpElapsed / JUMP_DURATION, 1);
      // sin curve: 0→peak→0
      const jumpY = -Math.sin(t * Math.PI) * JUMP_HEIGHT;
      dinoYRef.current = jumpY;
      setDinoY(jumpY);
      if (t >= 1) {
        isJumpingRef.current = false;
        setIsJumping(false);
        dinoYRef.current = 0;
        setDinoY(0);
      }
    }

    // -- Score --
    if (timestamp - lastScoreTickRef.current > TICK_INTERVAL) {
      lastScoreTickRef.current = timestamp;
      scoreRef.current += 1;
      setScore(scoreRef.current);
    }

    // -- Collision detection --
    // Dino occupies approximately the left half of the container
    // centred at CONTAINER_WIDTH/2 - DINO_WIDTH/2
    const dinoLeft = CONTAINER_WIDTH / 2 - DINO_WIDTH / 2;
    const dinoRight = dinoLeft + DINO_WIDTH - 6; // 6px tolerance
    const dinoBottom = GROUND_Y + DINO_HEIGHT; // from bottom of container
    // dinoYRef.current is negative when jumping (upward), so subtracting it raises the top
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
    // Reset state
    scoreRef.current = 0;
    isJumpingRef.current = false;
    dinoYRef.current = 0;
    setScore(0);
    setIsJumping(false);
    setDinoY(0);
    setObstacleX(CONTAINER_WIDTH + 50);
    obstacleXRef.current = CONTAINER_WIDTH + 50;

    setGameState('running');
    gameStateRef.current = 'running';

    cancelAnimationFrame(animFrameRef.current);
    animFrameRef.current = requestAnimationFrame((ts) => {
      obstacleStartRef.current = ts;
      lastScoreTickRef.current = ts;
      animFrameRef.current = requestAnimationFrame(gameLoop);
    });

    // Focus game area for keyboard input
    gameAreaRef.current?.focus();
  }, [gameLoop]);

  // ── Jump ─────────────────────────────────────────────────────────────────
  const jump = useCallback(() => {
    if (gameStateRef.current !== 'running' || isJumpingRef.current) return;
    isJumpingRef.current = true;
    setIsJumping(true);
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
        style={{ position: 'relative' }}
      >
        {/* Ground strip */}
        <div className="dino-ground" />

        {/* Dino */}
        <div
          className="dino-runner"
          style={{
            transform: `translateY(${dinoY}px)`,
            animationPlayState: gameState === 'running' ? 'running' : 'paused',
          }}
          aria-hidden="true"
        />

        {/* Obstacle — only show while running or gameover */}
        {gameState !== 'idle' && (
          <div
            className="dino-obstacle"
            style={{
              right: 'auto',
              left: obstacleX,
              animationName: 'none', // driven by JS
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
