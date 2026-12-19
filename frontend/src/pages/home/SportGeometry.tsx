type Geometry = 'lanes' | 'court' | 'pitch' | 'hoops' | 'pool' | 'oval' | 'orbit';

export function SportGeometry({ shape, className = '' }: { shape: Geometry; className?: string }) {
  return <svg className={'sport-geometry ' + className} aria-hidden="true" focusable="false" fill="none" stroke="currentColor">
    <use href={'/media/landing/sport-geometry.svg#' + shape} />
  </svg>;
}

export function disciplineGeometry(slug: string, category: string): Geometry {
  if (slug === 'athletics') return 'oval';
  if (slug === 'basketball') return 'hoops';
  if (slug === 'swimming' || /aquatic/i.test(category)) return 'pool';
  if (['football', 'hockey', 'cricket', 'rugby'].includes(slug)) return 'pitch';
  if (/racket/i.test(category) || ['badminton', 'tennis'].includes(slug)) return 'court';
  return 'orbit';
}
