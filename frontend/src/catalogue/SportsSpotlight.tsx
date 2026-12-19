import { lazy, Suspense, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../components/Icon';
import { SportNotice, SportRetry } from './SportStatus';
import type { Sport } from './data';
import { getSportArtwork, sportStudy } from './sportArtwork';
import { hasPhotoCredit } from './PhotoCredits';
import { useCarouselMode } from '../pages/home/useCarouselMode';
import './spotlight.css';

const DepthCarousel = lazy(() => import('../pages/home/react-bits/DepthCarousel'));
const subjects = [
  ['cricket', '#58e7a3'], ['football', '#cbf857'], ['basketball', '#ff9d61'], ['badminton', '#8cb1ff'],
  ['swimming', '#d1ff3d'], ['tennis', '#ffec69'], ['athletics', '#ffb073'], ['boxing', '#ff8b9c'],
] as const;

function Prism({ sports }: { sports: readonly Sport[] }) {
  const entries = useMemo(() => [
    ...subjects.flatMap(([slug, accent]) => {
      const sport = sports.find((item) => item.slug === slug);
      return sport ? [{ sport, accent }] : [];
    }),
    ...sports.filter(({ slug }) => !subjects.some(([subject]) => slug === subject))
      .map((sport) => ({ sport, accent: 'var(--electric-volt)' })),
  ], [sports]);
  const items = useMemo(() => entries.map(({ sport }) => {
    const art = getSportArtwork(sport, 'spotlight');
    return { image: art.src, alt: art.alt, srcSet: art.srcSet, sizes: '(max-width: 620px) 75vw, 440px',
      position: art.position, fallback: sportStudy(sport.slug) };
  }), [entries]);
  const mode = useCarouselMode();
  const [selection, select] = useState<string>();
  const [photoReady, setPhotoReady] = useState(false);
  const tabs = useRef<HTMLDivElement>(null);
  const pointer = useRef<{ id: number; x: number; y: number } | null>(null);
  const count = entries.length;
  const selected = Math.max(0, entries.findIndex(({ sport }) => sport.slug === selection));
  if (!count) return <p className="spotlight-empty">No sports are currently published.</p>;
  const active = entries[selected];
  const neighbour = (delta: number) => (selected + delta + count) % count;
  // Keep the central and adjacent image nodes stable during a one-card move.
  const positions = new Map([[neighbour(-1), -1], [neighbour(1), 1], [selected, 0]]);
  const choose = (index: number) => select(entries[index].sport.slug);
  const depthEnabled = mode !== 'static' && count > 1;

  function keyboard(event: KeyboardEvent<HTMLButtonElement>) {
    const next = event.key === 'ArrowRight' ? neighbour(1) : event.key === 'ArrowLeft' ? neighbour(-1)
      : event.key === 'Home' ? 0 : event.key === 'End' ? count - 1 : undefined;
    if (next === undefined) return;
    event.preventDefault();
    choose(next);
    tabs.current?.querySelectorAll('button')[next]?.focus();
  }

  function start(event: PointerEvent<HTMLDivElement>) {
    if (count < 2 || !event.isPrimary || event.button !== 0) return;
    pointer.current = { id: event.pointerId, x: event.clientX, y: event.clientY };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function move(event: PointerEvent<HTMLDivElement>) {
    if (event.pointerType !== 'mouse' || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const frame = event.currentTarget.getBoundingClientRect();
    event.currentTarget.style.setProperty('--light-x', `${event.clientX - frame.left}px`);
    event.currentTarget.style.setProperty('--light-y', `${event.clientY - frame.top}px`);
  }

  function end(event: PointerEvent<HTMLDivElement>) {
    const origin = pointer.current;
    if (!origin || origin.id !== event.pointerId) return;
    pointer.current = null;
    const dx = event.clientX - origin.x;
    const dy = event.clientY - origin.y;
    if (Math.abs(dx) >= 45 && Math.abs(dx) > Math.abs(dy) * 1.3) choose(neighbour(dx < 0 ? 1 : -1));
  }

  const staticFrames = <div className="spotlight-frames">
        {entries.map(({ sport, accent }, index) => {
          const position = positions.get(index);
          if (position === undefined) return null;
          const main = position === 0;
          const artwork = getSportArtwork(sport, 'spotlight');
          return <div className="spotlight-frame" key={sport.slug} data-position={position} aria-hidden={!main || undefined}
            style={{ '--frame-accent': accent } as CSSProperties}>
            {(main || photoReady) && <img src={artwork.src} srcSet={artwork.srcSet}
              sizes={main ? '(max-width: 700px) 94vw, 62vw' : '(max-width: 700px) 1px, 38vw'}
              alt={main ? artwork.alt : ''} draggable={false} style={{ objectPosition: artwork.position }}
              loading={main ? 'eager' : 'lazy'} fetchPriority={main ? 'high' : 'low'}
              onLoad={main ? () => setPhotoReady(true) : undefined} onError={({ currentTarget }) => {
                const fallback = sportStudy(sport.slug);
                if (currentTarget.getAttribute('src') !== fallback) {
                  currentTarget.removeAttribute('srcset');
                  currentTarget.src = fallback;
                }
                if (main) setPhotoReady(true);
              }} />}
          </div>;
        })}
      </div>;
  return <div className="spotlight-prism" style={{ '--prism-accent': active.accent, '--frame-accent': active.accent } as CSSProperties}>
    <div className="spotlight-stage" onPointerDown={depthEnabled ? undefined : start} onPointerMove={depthEnabled ? undefined : move}
      onPointerUp={depthEnabled ? undefined : end} onPointerCancel={() => { pointer.current = null; }}
      onLostPointerCapture={() => { pointer.current = null; }}>
      {depthEnabled ? <Suspense fallback={staticFrames}>
        <DepthCarousel items={items} initialIndex={selected} selectedIndex={selected} symmetric
          ariaLabel="Sports Spotlight images" autoplay={false} loop showIndicators={false} showControls={false}
          depth={220} spread={mode === 'compact' ? 124 : 260} tilt={14} tiltDirection="right"
          perspective={1400} visibleCards={2} falloff={0.15} blur={2}
          cardWidth={mode === 'compact' ? 230 : 440} cardHeight={mode === 'compact' ? 150 : 265} onChange={choose} />
      </Suspense> : staticFrames}
      {selection && <span className="spotlight-sweep" key={active.sport.slug} aria-hidden="true" />}
    </div>
    <div className="spotlight-tabs" role="tablist" aria-label="Spotlight sports" ref={tabs}>
      {entries.map(({ sport }, index) => <button key={sport.slug} type="button" role="tab" id={'spotlight-tab-' + sport.slug}
        tabIndex={index === selected ? 0 : -1} aria-controls="spotlight-panel" aria-selected={index === selected}
        onKeyDown={keyboard} onClick={() => choose(index)}>{sport.name}</button>)}
    </div>
    <div className="spotlight-lower">
      <div id="spotlight-panel" role="tabpanel" aria-labelledby={'spotlight-tab-' + active.sport.slug}>
        <div className="spotlight-caption" key={active.sport.slug}>
          <div>
            <p className="spotlight-category">{active.sport.category}</p>
            <h3>{active.sport.name}</h3>
            <p className="spotlight-meta">{active.sport.setting} · {active.sport.format}</p>
            <p className="spotlight-summary">{active.sport.summary}</p>
          </div>
          <div className="spotlight-actions">
            <Link className="button" to={'/sports/' + active.sport.slug}>Explore sport <Icon name="diagonal" /></Link>
            <Link className="button button--ghost" to={'/facilities?sport=' + encodeURIComponent(active.sport.slug)}>Explore facilities</Link>
          </div>
        </div>
      </div>
      {count > 1 && <div className="spotlight-controls" aria-label="Spotlight navigation">
        <button type="button" className="spotlight-direction" aria-label="Previous featured sport" onClick={() => choose(neighbour(-1))}>
          <span className="spotlight-arrow-back"><Icon name="arrow" /></span>
        </button>
        <button type="button" className="spotlight-direction" aria-label="Next featured sport" onClick={() => choose(neighbour(1))}>
          <Icon name="arrow" />
        </button>
      </div>}
    </div>
    <div className="spotlight-credit">
      <span aria-hidden="true">{String(selected + 1).padStart(2, '0')} / {count}{' '}</span>
      <span className="sr-only" aria-live="polite">{active.sport.name}, {selected + 1} of {count}</span>
      {getSportArtwork(active.sport, 'spotlight').illustrative ? <span>· Sports illustration</span>
        : hasPhotoCredit(active.sport.image) && <a href="#photo-credits">· Photo credits</a>}
    </div>
  </div>;
}

export function SportsSpotlight({ sports, loading, error, retry }: {
  sports: readonly Sport[]; loading: boolean; error?: string; retry?: () => void;
}) {
  return <section className="sports-spotlight" aria-labelledby="sports-spotlight-title" id="sports-spotlight" tabIndex={-1}>
    <h2 id="sports-spotlight-title">Sports Spotlight</h2>
    {loading ? <div className="spotlight-placeholder"><p>Loading published sports…</p></div> : error ?
      retry ? <SportNotice title="Spotlight unavailable" message={error} error><SportRetry retry={retry} focusId="sports-spotlight" /></SportNotice>
        : <p className="spotlight-empty">Featured sports could not be loaded.</p>
      : <Prism sports={sports} />}
  </section>;
}
