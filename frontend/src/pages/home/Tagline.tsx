import type { CSSProperties } from 'react';
import { ManifestoFilm } from './ManifestoFilm';
import { SportGeometry } from './SportGeometry';

const lines = [
  ['Every', 'athlete.'],
  ['Every', 'arena.'],
  ['Every', 'ambition.'],
  ['One', 'SportSync.'],
];

export function Tagline() {
  return <section className="home-tagline" id="home-tagline" aria-labelledby="home-tagline-title">
    <div className="wrap home-tagline-inner">
      <SportGeometry shape="lanes" className="tagline-lanes" />
      <h2 id="home-tagline-title">
        {lines.map((line, row) => <span className="tagline-line" key={line[1]}>
          {row > 0 && ' '}
          {line.map((word, column) => <span className="tagline-word" key={word}
            style={{ '--word-start': (row * 2 + column) * 5 + '%' } as CSSProperties}>
            {column > 0 && ' '}{word}
          </span>)}
        </span>)}
      </h2>
      <ManifestoFilm />
    </div>
  </section>;
}
