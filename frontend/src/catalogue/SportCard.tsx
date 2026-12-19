import type { PointerEvent } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../components/Icon';
import type { Sport } from './data';
import { getSportArtwork, sportStudy } from './sportArtwork';
import './cards.css';

function moveEdgeLight(event: PointerEvent<HTMLAnchorElement>) {
  if (event.pointerType !== 'mouse' || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const link = event.currentTarget;
  link.style.setProperty('--edge-x', `${event.clientX - link.getBoundingClientRect().left}px`);
  if (!('edgeLight' in link.dataset)) link.dataset.edgeLight = '';
}

export function SportCard({ sport }: { sport: Sport }) {
  const artwork = getSportArtwork(sport, 'catalogue');
  return (
    <article className="sport-card">
      <Link to={'/sports/' + sport.slug} onPointerMove={moveEdgeLight}
        onPointerLeave={(event) => { delete event.currentTarget.dataset.edgeLight; }}>
        <img src={artwork.src} srcSet={artwork.srcSet} sizes="(max-width: 520px) 95vw, (max-width: 900px) 45vw, 30vw"
          alt={artwork.alt} style={{ objectPosition: artwork.position }} loading="lazy" width="720" height="520"
          onError={({ currentTarget: image }) => {
            const fallback = sportStudy(sport.slug);
            if (image.getAttribute('src') === fallback) return;
            image.removeAttribute('srcset');
            image.src = fallback;
            image.alt = `SportSync illustration for ${sport.name}`;
          }} />
        <span className="sport-card-edge" aria-hidden="true" />
        <div className="sport-card-content">
          <p className="sport-card-category">{sport.category}</p>
          <h3>{sport.name}</h3>
          <p className="sport-card-meta">
            <span>{sport.setting}</span>
            <span aria-hidden="true"> · </span>
            <span>{sport.format}</span>
          </p>
          {artwork.fallback && <span className="sport-card-artwork">SportSync artwork</span>}
          {artwork.illustrative && !artwork.fallback && <span className="sport-card-artwork">Sports illustration</span>}
          <span className="sport-card-icon" aria-hidden="true"><Icon name="diagonal" size={21} /></span>
        </div>
      </Link>
    </article>
  );
}
