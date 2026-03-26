'use client';

import { useState } from 'react';

interface ReadMoreButtonProps {
  /** Called when the button is clicked (e.g. open/close, navigate). */
  onClick?: () => void;
  /** When true the button shows "Read less" state visually. */
  expanded?: boolean;
  /** Accessible label override. */
  ariaLabel?: string;
}

/**
 * Pill-shaped "Read More" / "Read less" button.
 *
 * Styles are scoped to the `.rm-btn` class in globals.css so they don't affect
 * any other button in the application.
 *
 * If `expanded` prop is not provided the component manages its own toggle state
 * so it can be used as a self-contained element.
 */
export default function ReadMoreButton({
  onClick,
  expanded,
  ariaLabel,
}: ReadMoreButtonProps) {
  const [internalExpanded, setInternalExpanded] = useState(false);

  // Use controlled prop when provided, otherwise use internal state.
  const isExpanded = expanded !== undefined ? expanded : internalExpanded;

  const handleClick = () => {
    if (expanded === undefined) {
      setInternalExpanded((v) => !v);
    }
    onClick?.();
  };

  return (
    <button
      type="button"
      onClick={handleClick}
      aria-label={ariaLabel ?? (isExpanded ? 'Read less' : 'Read more')}
      aria-expanded={isExpanded}
      data-expanded={isExpanded ? 'true' : undefined}
      className="rm-btn"
    >
      <span className="rm-btn__label">{isExpanded ? 'Read less' : 'Read More'}</span>
    </button>
  );
}
