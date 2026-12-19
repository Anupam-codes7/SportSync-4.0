import { getEventArtwork, getSportArtwork, sportStudy } from '../catalogue/sportArtwork';
import type { Coach } from './api';

const trainingSurfaces = new Map<string, 'discovery' | 'catalogue' | 'detail'>([
  ['athletics', 'discovery'], ['football', 'catalogue'], ['badminton', 'catalogue'], ['swimming', 'detail'],
]);

export function coachArtwork({ portrait, isSynthetic, displayName, primarySport: sport }: Coach) {
  const surface = trainingSurfaces.get(sport.slug);
  const training = isSynthetic ? (surface
    ? getSportArtwork({ ...sport, image: `/media/${sport.slug}.webp`, imageAlt: `${sport.name} in practice` }, surface)
    : getEventArtwork(sport)) : undefined;
  const study = isSynthetic ? sportStudy(sport.slug) : undefined;
  return {
    image: portrait || training?.src,
    srcSet: portrait ? undefined : training?.srcSet,
    position: portrait ? undefined : training?.position,
    alt: isSynthetic ? '' : `Portrait of ${displayName}`,
    study,
  };
}
