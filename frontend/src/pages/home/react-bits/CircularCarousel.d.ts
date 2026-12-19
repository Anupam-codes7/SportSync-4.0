import type { RefObject } from 'react';

export type CircularNavigation = { step: (delta: number) => void; focus: (index: number) => void };
export type CircularItem = { src: string; alt: string; title: string; subtitle: string; position?: string };

export default function CircularCarousel(props: {
  items: CircularItem[]; initialIndex: number; preset: 'cylinder'; intro: 'rise'; cardWidth: number; aspectRatio: number;
  gap?: number; tilt?: number; perspective?: number; depthFade?: number;
  speed: number; captions: boolean; autoplay: 'off'; ariaLabel: string; fadeColor: string;
  navigationRef: RefObject<CircularNavigation | null>; onChange: (index: number) => void;
}): React.JSX.Element;
