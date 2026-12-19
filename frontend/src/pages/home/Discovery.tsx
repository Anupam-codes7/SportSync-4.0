import { lazy, Suspense, useMemo, useRef, useState } from 'react';
import type { CatalogueResponse, Sport } from '../../catalogue/data';
import { getSportArtwork, sportStudy } from '../../catalogue/sportArtwork';
import type { useRequest } from '../../catalogue/useRequest';
import { Icon } from '../../components/Icon';
import { LandingChoices, LandingError, LandingHeading, LandingLink, useNearSection } from './LandingParts';
import type { CircularNavigation } from './react-bits/CircularCarousel';
import { useCarouselMode } from './useCarouselMode';
import { disciplineGeometry, SportGeometry } from './SportGeometry';

const CircularCarousel = lazy(() => import('./react-bits/CircularCarousel'));

const editorialOrder = ['cricket', 'kabaddi', 'badminton', 'hockey', 'football'];
const illustratedSports: Record<string, string> = {
  football: 'An Indian footballer controlling the ball',
  badminton: 'An Indian player lunging for a badminton net return',
  swimming: 'An Indian swimmer taking a breath during freestyle',
};

function rank(slug: string) {
  const rank = editorialOrder.indexOf(slug);
  return rank < 0 ? editorialOrder.length : rank;
}

function SportArtwork({ sport, lead = false }: { sport: Sport; lead?: boolean }) {
  const art = getSportArtwork(sport, lead ? 'discovery' : 'catalogue');
  return <img src={art.src} srcSet={art.srcSet} sizes={lead ? '(max-width: 760px) 94vw, 51vw' : '168px'}
    width={lead ? 1024 : 320} height={lead ? 650 : 210} alt={lead ? art.alt : ''} loading="lazy" decoding="async"
    style={{ objectPosition: art.position }} onError={({ currentTarget }) => {
      const fallback = sportStudy(sport.slug);
      if (currentTarget.getAttribute('src') === fallback) return;
      currentTarget.removeAttribute('srcset');
      currentTarget.src = fallback;
      if (lead) currentTarget.alt = `SportSync illustration for ${sport.name}`;
    }} />;
}

function SportFeature({ sport }: { sport: Sport }) {
  const description = Object.hasOwn(illustratedSports, sport.slug) ? illustratedSports[sport.slug] : undefined;
  const image = '/media/velocity/' + sport.slug + '-foreground';
  return <figure className={`landing-image sport-editorial-media${description ? ' sport-editorial-cutout' : ''}`}>
    {description ? <picture>
      <source media="(max-width: 760px)" srcSet={image + '-small.webp'} />
      <img src={image + '.webp'} alt={description} loading="lazy" decoding="async" />
    </picture> : <SportArtwork sport={sport} lead />}
    <figcaption>{description || getSportArtwork(sport, 'discovery').illustrative
      ? 'Sports illustration' : 'Illustrative sports imagery'}</figcaption>
  </figure>;
}

function SportsCarousel({ sports }: { sports: Sport[] }) {
  const mode = useCarouselMode();
  const navigation = useRef<CircularNavigation>(null);
  const [index, setIndex] = useState(0);
  const selected = sports[index] ?? sports[0];
  const canRotate = mode !== 'static' && sports.length > 1;
  const items = useMemo(() => sports.map((sport) => {
    const art = getSportArtwork(sport, 'discovery');
    return { src: art.srcSet?.split(',')[0].trim().split(' ')[0] ?? art.src, alt: art.alt,
      title: sport.name, subtitle: sport.category, position: art.position };
  }), [sports]);

  function step(delta: number) {
    if (navigation.current) navigation.current.step(delta);
    else setIndex((current) => (current + delta + sports.length) % sports.length);
  }

  return <>
    {sports.length > 1 && <div className="sports-carousel-tools">
      <label className="landing-select"><span>Preview sport</span>
        <select value={selected.slug} onChange={(event) => {
          const next = sports.findIndex((sport) => sport.slug === event.target.value);
          if (navigation.current) navigation.current.focus(next);
          else setIndex(next);
        }}>
          {sports.map((sport) => <option key={sport.slug} value={sport.slug}>{sport.name}</option>)}
        </select>
      </label>
      <div className="collection-navigation">
        <button className="button button--ghost icon-action" type="button" onClick={() => step(-1)} aria-label="Previous sports">
          <span className="reverse-arrow"><Icon name="arrow" /></span>
        </button>
        <button className="button button--ghost icon-action" type="button" onClick={() => step(1)} aria-label="Next sports"><Icon name="arrow" /></button>
      </div>
    </div>}
    <div className="sport-editorial sport-carousel-editorial">
      <div className="sport-carousel-stage">
        {canRotate ? <Suspense fallback={<SportFeature sport={selected} />}>
          <CircularCarousel items={items} initialIndex={index} preset="cylinder" intro="rise" cardWidth={mode === 'compact' ? 196 : 338}
            aspectRatio={mode === 'compact' ? 1.08 : 1} gap={8} tilt={mode === 'compact' ? -4 : -7}
            perspective={mode === 'compact' ? 340 : 1350} depthFade={0.68}
            speed={14} captions autoplay="off" fadeColor="#090B10" ariaLabel="Published sports carousel"
            navigationRef={navigation} onChange={setIndex} />
        </Suspense> : <SportFeature key={selected.slug} sport={selected} />}
      </div>
      <div className="sport-editorial-copy landing-change" aria-live="polite" key={selected.slug}>
        <SportGeometry shape={disciplineGeometry(selected.slug, selected.category)} className="sport-readout-geometry" />
        <p className="landing-meta">{selected.category} · {selected.setting}</p>
        <h3>{selected.name}</h3><p>{selected.summary}</p>
        <LandingLink to={'/sports/' + selected.slug}>Explore {selected.name}</LandingLink>
      </div>
    </div>
  </>;
}

export function Discovery({ result, retry }: Pick<ReturnType<typeof useRequest<CatalogueResponse>>, 'result' | 'retry'>) {
  const [ref, near] = useNearSection();
  const [category, setCategory] = useState('');
  const catalogue = result.state === 'ready' ? result.value : null;
  const sports = useMemo(() => catalogue?.sports.filter((sport) => !category || sport.category === category)
    .sort((a, b) => rank(a.slug) - rank(b.slug)) ?? [], [catalogue, category]);

  return <section ref={ref} className="landing-band" id="home-sports" tabIndex={-1} aria-labelledby="home-sports-title">
    <div className="wrap">
      <LandingHeading id="home-sports-title" label="Sports discovery" title="Find your game."
        action={<LandingLink to="/sports">Explore all sports</LandingLink>}>
        {catalogue?.sports.length ? `Explore ${catalogue.sports.length} published sports by discipline.` : 'Browse the published sports catalogue by discipline.'}
      </LandingHeading>
      {catalogue && <LandingChoices label="Discipline" value={category}
        options={[['', 'All disciplines'], ...catalogue.categories.map((value) => [value, value] as const)]}
        onSelect={setCategory} />}
      {result.state === 'loading' && <p role="status">Loading the sports catalogue…</p>}
      {result.state === 'error' && <LandingError message={result.message} retry={retry} />}
      {catalogue && !sports.length && <p>No published sports in this selection.</p>}
      {!near && sports.length > 0 && <div className="sports-gallery-placeholder" aria-hidden="true" />}
      {near && sports.length > 0 && <SportsCarousel key={category} sports={sports} />}
    </div>
  </section>;
}
