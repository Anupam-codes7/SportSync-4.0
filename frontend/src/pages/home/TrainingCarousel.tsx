import { lazy, Suspense, useMemo, useState, type ReactNode } from 'react';
import { useRequest } from '../../catalogue/useRequest';
import { sportStudy } from '../../catalogue/sportArtwork';
import { coachArtwork } from '../../coaching/coachArtwork';
import { readCoaching, type CoachDirectory } from '../../coaching/api';
import { Icon } from '../../components/Icon';
import { LandingError, LandingLink } from './LandingParts';
import { useCarouselMode } from './useCarouselMode';

const DepthCarousel = lazy(() => import('./react-bits/DepthCarousel'));
const loadCoaches = (_: string, signal: AbortSignal) => readCoaching<CoachDirectory>('coaches/', signal);

export function TrainingCarousel({ fallback }: { fallback: ReactNode }) {
  const { result, retry } = useRequest('', loadCoaches);
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const mode = useCarouselMode();
  const coaches = useMemo(() => result.state === 'ready'
    ? [...result.value.results].sort((a, b) => Number(Boolean(b.portrait)) - Number(Boolean(a.portrait))).slice(0, 8)
    : [], [result]);
  const coach = coaches[index] ?? coaches[0];
  const items = useMemo(() => coaches.map((coach) => {
    const artwork = coachArtwork(coach);
    const fallback = artwork.study ?? sportStudy(coach.primarySport.slug);
    return { image: artwork.image || fallback, srcSet: artwork.srcSet, position: artwork.position, fallback, fallbackAlt: '',
      sizes: '(max-width: 620px) 180px, 252px',
      alt: artwork.image && !coach.isSynthetic ? artwork.alt : `Illustrative ${coach.primarySport.name} imagery` };
  }), [coaches]);

  if (result.state === 'loading') return <div>{fallback}<p role="status" className="sr-only">Loading published coaches…</p></div>;
  if (result.state === 'error') return <LandingError message={result.message} retry={retry} />;
  if (!coach) return <p>No published coaches are available to preview.</p>;

  const canRotate = mode !== 'static' && coaches.length > 1;
  const photo = items[index] ?? items[0];
  const preview = <img src={photo.image} srcSet={photo.srcSet} sizes="(max-width: 760px) 94vw, 50vw" alt={photo.alt}
    style={{ objectPosition: photo.position }} loading="lazy" width={640} height={426}
    onError={({ currentTarget }) => {
      if (currentTarget.getAttribute('src') === photo.fallback) return;
      currentTarget.removeAttribute('srcset');
      currentTarget.alt = photo.fallbackAlt;
      currentTarget.src = photo.fallback;
    }} />;
  return <section className="training-carousel" aria-label="Published coaches">
    <figure className="coach-carousel-figure">
      {canRotate ? <Suspense fallback={preview}>
        <DepthCarousel items={items} initialIndex={index} ariaLabel="Published coaches carousel" depth={220} spread={90} tilt={22}
          tiltDirection="right" perspective={1400} visibleCards={4} falloff={0.2} blur={6}
          autoplay={playing} loop showIndicators={false} cardWidth={mode === 'compact' ? 180 : 252}
          cardHeight={mode === 'compact' ? 195 : 258} onChange={setIndex} onInteraction={() => setPlaying(false)} />
      </Suspense> : preview}
      {(!coach.portrait || coach.isSynthetic) && <figcaption>Illustrative training imagery</figcaption>}
    </figure>
    {coaches.length > 1 && <div className="training-carousel-controls">
      {canRotate ? <button type="button" className="button button--ghost" onClick={() => setPlaying(!playing)}>
        <Icon name={playing ? 'pause' : 'play'} />{playing ? 'Pause coach previews' : 'Play coach previews'}
      </button> : <div className="collection-navigation">
        <button type="button" className="button button--ghost icon-action" aria-label="Previous coach"
          onClick={() => setIndex((index + coaches.length - 1) % coaches.length)}><span className="reverse-arrow"><Icon name="arrow" /></span></button>
        <button type="button" className="button button--ghost icon-action" aria-label="Next coach"
          onClick={() => setIndex((index + 1) % coaches.length)}><Icon name="arrow" /></button>
      </div>}
    </div>}
    <div className="coach-carousel-copy" aria-live={playing ? 'off' : 'polite'}>
      <div className="coach-selected" key={coach.reference}>
        <p className="landing-meta">{coach.primarySport.name}{coach.isSynthetic ? ' · Demo profile' : ''}</p>
        <h3>{coach.displayName}</h3>
        {coach.focus && <p>{coach.focus}</p>}
      </div>
      <LandingLink to={'/coaches/' + coach.reference}>View coach profile</LandingLink>
    </div>
  </section>;
}
