import { useSyncExternalStore } from 'react';

const motionQuery = '(prefers-reduced-motion: reduce)';
const narrowQuery = '(max-width: 620px)';

function subscribe(notify: () => void) {
  const queries = [matchMedia(motionQuery), matchMedia(narrowQuery)];
  queries.forEach((query) => query.addEventListener('change', notify));
  return () => queries.forEach((query) => query.removeEventListener('change', notify));
}

function readMode() {
  if (matchMedia(motionQuery).matches || !CSS.supports('transform-style', 'preserve-3d')
    || !('IntersectionObserver' in window) || !('ResizeObserver' in window)) return 'static';
  return matchMedia(narrowQuery).matches ? 'compact' : 'full';
}

export function useCarouselMode() {
  return useSyncExternalStore(subscribe, readMode, () => 'static');
}
