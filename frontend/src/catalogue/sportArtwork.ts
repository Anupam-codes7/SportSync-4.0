import { featuredEditorial, photoSources, type Sport } from './data';

type Surface = 'discovery' | 'catalogue' | 'detail' | 'spotlight';
export const detailArtworkSizes = '(max-width: 640px) 100vw, (max-width: 1600px) 64vw, 970px';

interface Artwork {
  src: string;
  srcSet?: string;
  alt: string;
  position?: string;
  illustrative?: boolean;
  fallback?: boolean;
}

function photograph(file: string, alt: string, position: string, fullWidth = 1440): Artwork {
  const path = '/media/editorial/' + file;
  return { src: path + '.webp', srcSet: path + '-small.webp 640w, ' + path + '.webp ' + fullWidth + 'w', alt, position };
}

const editorialArtwork: Record<string, Partial<Record<Surface, Artwork>>> = {
  '/media/athletics.webp': {
    discovery: {
      src: '/media/velocity/athletics-discovery.webp',
      srcSet: '/media/velocity/athletics-discovery-mobile.webp 650w, /media/velocity/athletics-discovery.webp 1200w',
      alt: 'Illustration of a racing wheelchair athlete and two runners training together on a track',
      position: '54% 49%',
      illustrative: true,
    },
    detail: photograph('athletics-detail', 'Two women running together on a red outdoor track', '57% 32%'),
    spotlight: photograph('athletics-detail', 'Two women running together on a red outdoor track', '57% 29%'),
  },
  '/media/football.webp': {
    discovery: photograph('football-discovery', 'A player running toward a football on a sunlit practice pitch', '51% 57%', 1024),
    catalogue: photograph('football-catalogue', 'Footballers practicing a shot on goal, seen through the net', '51% 53%'),
    spotlight: photograph('football-discovery', 'A player running toward a football on a sunlit practice pitch', '51% 52%', 1024),
  },
  '/media/badminton.webp': {
    discovery: photograph('badminton-discovery', 'A player follows the shuttle with his racket raised on an indoor court', '55% 46%'),
    catalogue: photograph('badminton-catalogue', 'A badminton player with his racket beside the court net', '61% 45%'),
    spotlight: photograph('badminton-discovery', 'A player follows the shuttle with his racket raised on an indoor court', '55% 41%'),
  },
  '/media/swimming.webp': {
    catalogue: photograph('swimming-catalogue', 'A swimmer practicing freestyle between lane ropes', '59% 63%'),
    detail: photograph('swimming-detail', 'A swimmer in a blue cap and goggles mid-stroke beside the pool edge', '64% 53%'),
    spotlight: photograph('swimming-detail', 'A swimmer in a blue cap and goggles mid-stroke beside the pool edge', '64% 52%'),
  },
};

const illustrationPositions: Record<string, Partial<Record<Surface, string>>> = {
  '/media/athletics.webp': { catalogue: '54% 48%' },
  '/media/football.webp': { detail: '50% 40%' },
  '/media/badminton.webp': { detail: '55% 40%' },
  '/media/swimming.webp': {},
};

const spotlightPositions: Record<string, string> = {
  '/media/cricket-spotlight.webp': '52% 11%',
  '/media/basketball-spotlight.webp': '50% 3%',
  '/media/tennis-spotlight.webp': '50% 23%',
  '/media/boxing-spotlight.webp': '50% 48%',
};

const actionArtwork = new Map([
  ['hockey', 'Two Indian women competing for the ball in field hockey'],
  ['kabaddi', 'An Indian kabaddi raider lunging toward two defenders'],
]);

const newArtwork = new Map([
  ['volleyball', 'Indian volleyball players attack at the net on an indoor court'],
  ['table-tennis', 'An Indian table tennis player makes a forehand return'],
  ['squash', 'An Indian squash player lunges on an enclosed court'],
  ['pickleball', 'A recreational doubles group plays pickleball on an outdoor court'],
  ['water-polo', 'An Indian water polo player holds the ball above the pool'],
  ['karate', 'An Indian karate athlete practices a kata stance on a mat'],
  ['taekwondo', 'Indian taekwondo athletes train with a chest pad'],
  ['judo', 'Two Indian judoka practice a grip exchange on a mat'],
  ['wrestling', 'Two Indian freestyle wrestlers engage on a competition mat'],
  ['gym-fitness', 'An Indian athlete trains with dumbbells in a gym'],
  ['yoga', 'An Indian group practices yoga in a modern studio'],
  ['gymnastics', 'An Indian gymnast holds a balance on a beam'],
  ['archery', 'An Indian archer draws a recurve bow at a range'],
  ['chess', 'Two Indian chess players study a tournament position'],
]);

const studies = new Set(['athletics', 'football', 'badminton', 'swimming', 'cricket', 'basketball', 'volleyball', 'hockey',
  'kabaddi', 'tennis', 'table-tennis', 'squash', 'pickleball', 'water-polo', 'boxing', 'karate', 'taekwondo', 'judo',
  'wrestling', 'gym-fitness', 'yoga', 'gymnastics', 'archery', 'chess']);

export function sportStudy(slug: string) {
  return studies.has(slug) ? '/media/sport-studies/' + slug + '.svg' : '/media/sport-track-artwork.webp';
}

export function getSportArtwork(sport: Pick<Sport, 'slug' | 'name' | 'image' | 'imageAlt'>, surface: Surface): Artwork {
  if (sport.image === '/media/sport-track-artwork.webp' || !sport.image) {
    const existing = actionArtwork.get(sport.slug);
    const action = existing ?? newArtwork.get(sport.slug);
    if (action) {
      const path = existing ? '/media/landing/' + sport.slug + '-action' : '/media/sports-phase08/' + sport.slug;
      return { src: path + '.webp', srcSet: path + (existing ? '-small.webp 640w, ' : '-small.webp 480w, ') + path + '.webp 1280w',
        alt: action, position: '50% 60%', illustrative: true };
    }
    return { src: sportStudy(sport.slug), alt: `SportSync illustration of ${sport.name} equipment or playing area`,
      illustrative: true, fallback: true };
  }
  const editorial = Object.hasOwn(editorialArtwork, sport.image) ? editorialArtwork[sport.image] : undefined;
  const illustration = Object.hasOwn(illustrationPositions, sport.image) ? illustrationPositions[sport.image] : undefined;
  return editorial?.[surface] ?? {
    src: sport.image,
    srcSet: photoSources(sport.image),
    alt: sport.imageAlt,
    position: illustration?.[surface] ?? (Object.hasOwn(spotlightPositions, sport.image) ? spotlightPositions[sport.image] : undefined),
    illustrative: false,
    fallback: sport.image === '/media/sport-track-artwork.webp',
  };
}

export function getEventArtwork(sport: Pick<Sport, 'slug' | 'name'>): Artwork {
  const registered = featuredEditorial.find(({ slug }) => slug === sport.slug);
  const publishedImage = Object.keys(spotlightPositions).find((path) => path === `/media/${sport.slug}-spotlight.webp`);
  return getSportArtwork(registered ?? { ...sport, image: publishedImage ?? '', imageAlt: `${sport.name} in play` }, 'spotlight');
}
