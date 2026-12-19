export default function DepthCarousel(props: {
  items: { image: string; alt: string; srcSet?: string; sizes?: string; position?: string; fallback?: string; fallbackAlt?: string }[];
  initialIndex: number; selectedIndex?: number; symmetric?: boolean; ariaLabel: string; autoplay: boolean; loop: boolean;
  showIndicators: boolean; depth: number; spread: number; tilt: number; tiltDirection: 'right';
  showControls?: boolean;
  perspective: number; visibleCards: number; falloff: number; blur: number;
  cardWidth: number; cardHeight: number; onChange: (index: number) => void;
  onInteraction?: () => void;
}): React.JSX.Element;
