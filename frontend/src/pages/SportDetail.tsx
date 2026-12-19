import { useEffect } from 'react';
import { Link, useParams } from 'react-router-dom';
import { motion, useReducedMotion } from 'motion/react';
import { getCatalogue, getSport, type Sport } from '../catalogue/data';
import { PhotoCredits } from '../catalogue/PhotoCredits';
import { detailArtworkSizes, getSportArtwork } from '../catalogue/sportArtwork';
import { useRequest } from '../catalogue/useRequest';
import { Icon } from '../components/Icon';
import { BrowseSports, SportLoading, SportNotice, SportRetry } from '../catalogue/SportStatus';
import { bookingPath, facilityPath, getFacilities } from '../facilities/data';
import './catalogue.css';

function loadPublishedSports(_key: string, signal: AbortSignal) {
  return getCatalogue(new URLSearchParams(), signal);
}

function loadSportFacilities(slug: string, signal: AbortSignal) {
  return getFacilities(new URLSearchParams({ sport: slug }).toString(), signal);
}

function SportFacilities({ sport }: { sport: Sport }) {
  const { result, retry } = useRequest(sport.slug, loadSportFacilities);
  return <section className="sport-detail-facilities" aria-labelledby="sport-facilities-title" id="sport-facilities" tabIndex={-1}>
    <h2 id="sport-facilities-title">{sport.name} facilities</h2>
    {result.state === 'loading' && <p role="status">Checking published facilities…</p>}
    {result.state === 'error' && <div><p role="alert">{result.message}</p><SportRetry retry={retry} focusId="sport-facilities" /></div>}
    {result.state === 'ready' && (result.value.entries.length ? <>
      <ul>{result.value.entries.map((facility) => <li key={facilityPath(facility)}>
        <div><Link className="text-link" to={facilityPath(facility)}>{facility.name}</Link>
          <p>{facility.venue.name}{facility.isSynthetic ? ' · Demo facility' : ''}</p></div>
        <Link className="button button--ghost" to={bookingPath(facility)} aria-label={`Check availability for ${facility.name}`}>
          Check availability <Icon name="diagonal" />
        </Link>
      </li>)}</ul>
      <Link className="text-link" to={'/facilities?sport=' + encodeURIComponent(sport.slug)}>
        Find {sport.name.toLowerCase()} facilities <Icon name="arrow" />
      </Link>
    </> : <p>No bookable facilities are currently listed for this sport. <Link className="text-link" to="/facilities">Explore other facilities</Link></p>)}
  </section>;
}

function MoreSports({ sport }: { sport: Sport }) {
  const { result, retry } = useRequest('', loadPublishedSports);
  const related = result.state === 'ready'
    ? result.value.sports
      .filter((item) => item.slug !== sport.slug)
      .sort((a, b) => Number(b.category === sport.category) - Number(a.category === sport.category))
      .slice(0, 3)
    : [];

  return (
    <nav className="sport-detail-related" aria-labelledby="more-sports" id="related-sports" tabIndex={-1}>
      <div className="sport-detail-related-heading">
        <h2 id="more-sports">Explore more sports</h2>
        <Link className="text-link" to={'/sports?' + new URLSearchParams({ category: sport.category })}>
          Browse {sport.category.toLowerCase()} <Icon name="arrow" />
        </Link>
      </div>
      {result.state === 'error' && <div className="related-notice">
        <p role="alert">Related sports are temporarily unavailable.</p>
        <SportRetry retry={retry} focusId="related-sports" />
      </div>}
      {result.state === 'ready' && related.length === 0 && <p className="related-notice">No other sports are published yet. <Link className="text-link" to="/sports">Browse the catalogue</Link></p>}
      {related.length > 0 && (
        <ul className="sport-detail-related-list" role="list">
          {related.map((item) => (
            <li key={item.slug}>
              <Link to={'/sports/' + item.slug}>
                <span className="related-sport-name">{item.name}</span>
                <span className="related-sport-category">{item.category}</span>
                <Icon name="diagonal" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </nav>
  );
}

export default function SportDetail() {
  const { slug = '' } = useParams();
  const { result, retry } = useRequest(slug, getSport);
  const reduced = useReducedMotion();
  const sport = result.state === 'ready' ? result.value : null;

  useEffect(() => { document.title = sport ? sport.name + ' | SportSync' : 'Sport Details | SportSync'; }, [sport]);

  if (result.state === 'loading') return <SportLoading detail />;
  if (result.state === 'error') return <div className="wrap"><SportNotice level={1} title="Sport temporarily unavailable" message={result.message} error>
    <SportRetry retry={retry} /><BrowseSports />
  </SportNotice></div>;
  if (!sport) return <div className="wrap"><SportNotice level={1} title="Sport not found" message="This sport may have moved or is no longer listed in the catalogue.">
    <BrowseSports />
  </SportNotice></div>;
  const artwork = getSportArtwork(sport, 'detail');

  return (
    <article className="sport-detail-page">
      <header className="sport-detail-hero">
        <motion.div className="wrap sport-detail-heading" initial={reduced ? false : { y: 8 }} animate={{ y: 0 }} transition={{ duration: reduced ? 0 : .35 }}>
          <Link className="detail-back" to="/sports">Sports catalogue</Link>
          <p className="eyebrow">{sport.category}</p>
          <h1>{sport.name}</h1>
          <p>{sport.summary}</p>
          <a className="detail-back" href="#sport-facilities">Explore facilities <Icon name="diagonal" /></a>
        </motion.div>
        <div className="sport-detail-image">
          <motion.img src={artwork.src} srcSet={artwork.srcSet} sizes={detailArtworkSizes} alt={artwork.alt}
            style={{ objectPosition: artwork.position }} fetchPriority="high"
            initial={reduced ? false : { scale: 1.04 }} animate={{ scale: 1 }} transition={{ duration: reduced ? 0 : .55 }}
            width="1536" height="1024" />
          <svg className="sport-detail-trajectory" aria-hidden="true" viewBox="0 0 100 100">
            <path d="M15 88 Q 50 12 85 88" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          {artwork.illustrative && <span className="sport-detail-illustration">Illustrative image</span>}
          {artwork.fallback && <span className="sport-detail-illustration">SportSync artwork · Photo unavailable</span>}
        </div>
      </header>
      <div className="wrap sport-detail-content">
        <section className="sport-detail-rail" aria-labelledby="sport-information">
          <h2 className="sr-only" id="sport-information">Sport information</h2>
          <dl>
            <div><dt>Discipline</dt><dd>{sport.category}</dd></div>
            <div><dt>Setting</dt><dd>{sport.setting}</dd></div>
            <div><dt>Format</dt><dd>{sport.format}</dd></div>
          </dl>
        </section>
        <div className="sport-detail-body">
          <section aria-labelledby="sport-overview">
            <h2 id="sport-overview">About {sport.name.toLowerCase()}</h2>
            <p>{sport.description}</p>
            <PhotoCredits image={sport.image} />
          </section>
          {sport.equipment.length > 0 && (
            <section className="sport-detail-equipment" aria-labelledby="sport-equipment">
              <h2 id="sport-equipment">What to bring</h2>
              <ul role="list">{sport.equipment.map((item) => <li key={item}>{item}</li>)}</ul>
            </section>
          )}
        </div>
        <SportFacilities sport={sport} />
        <section className="sport-detail-facilities" aria-labelledby="sport-next-steps">
          <h2 id="sport-next-steps">More ways to play {sport.name}</h2>
          <div className="landing-actions">
            {([['/coaches', 'Find coaches'], ['/programmes', 'Explore training programmes'],
              ['/events', 'Find upcoming events'], ['/equipment', 'Browse equipment']] as const).map(([path, label]) => (
              <Link className="button button--ghost" key={path} to={path + '?' + new URLSearchParams({ sport: sport.slug })}>
                {label} <Icon name="diagonal" />
              </Link>
            ))}
          </div>
        </section>
        <MoreSports sport={sport} />
      </div>
    </article>
  );
}
