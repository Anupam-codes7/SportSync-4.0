import { useState, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { Brand } from '../components/Brand';
import './brand-specimen.css';

const markSizes = [16, 24, 32, 48, 64];

const typeSamples = [
  ['display-xl', 'Display XL', 'Find your next move.'],
  ['display-lg', 'Display Large', 'The playing field'],
  ['display-md', 'Display Medium', 'Play with purpose'],
  ['h1', 'Heading 1', 'Football'],
  ['h2', 'Heading 2', 'About the sport'],
  ['h3', 'Heading 3', 'Training sessions'],
  ['h4', 'Heading 4', 'What to bring'],
  ['body-lg', 'Body Large', 'Discover a discipline and build confidence at your own pace.'],
  ['body', 'Body', 'Start with the fundamentals, then choose the pace and format that work for you.'],
  ['body-sm', 'Body Small', 'Check the format and equipment before your first session.'],
  ['nav', 'Navigation', 'Home   Sports   The track'],
  ['button', 'Button', 'Explore sports'],
  ['form-label', 'Form label', 'Search sports'],
  ['form-helper', 'Form helper', 'Try football or swimming.'],
  ['caption', 'Caption', 'Outdoor training court'],
  ['eyebrow', 'Eyebrow', 'Sports catalogue'],
  ['metadata', 'Technical metadata', 'LANE 02 · 400 M'],
  ['numeric', 'Numeric metric', '06:24.58'],
  ['scoreboard', 'Scoreboard', '24 – 18'],
  ['footer', 'Footer', 'The Athlete’s Operating System'],
] as const;

export default function BrandSpecimen() {
  const [replay, setReplay] = useState(0);

  return (
    <section className="wrap brand-specimen" aria-labelledby="specimen-title">
      <header className="specimen-intro">
        <p className="eyebrow">Development</p>
        <h1 id="specimen-title" className="type-display-lg">Brand specimen</h1>
        <p className="type-body-lg">The SportSync runner, Kinetic Blue and Electric Volt, and the application type scale.</p>
      </header>

      <section className="specimen-section" aria-labelledby="lockups">
        <h2 id="lockups">Logo system</h2>
        <div className="specimen-lockups">
          <figure className="specimen-tile specimen-primary">
            <Brand variant="stacked" />
            <figcaption>Stacked lockup</figcaption>
          </figure>
          <figure className="specimen-tile">
            <Brand variant="wordmark" />
            <figcaption>Wordmark</figcaption>
          </figure>
          <figure className="specimen-tile specimen-on-dark">
            <Brand tone="light" />
            <figcaption>Dark-background lockup</figcaption>
          </figure>
          <figure className="specimen-tile specimen-on-light">
            <Brand tone="dark" />
            <figcaption>Light-background lockup</figcaption>
          </figure>
        </div>
        <div className="specimen-tile specimen-assets">
          {markSizes.map((size) => (
            <figure className="specimen-mark-size" key={size}
              style={{ '--brand-compact-size': size + 'px' } as CSSProperties}>
              <Brand variant="compact" />
              <figcaption>{size} px</figcaption>
            </figure>
          ))}
          <figure className="specimen-mark-size">
            <img src="/favicon.svg?v=14" alt="" width="24" height="24" />
            <figcaption>Favicon</figcaption>
          </figure>
          <figure className="specimen-mark-size">
            <img src="/apple-touch-icon.png?v=14" alt="" width="48" height="48" className="specimen-app-icon" />
            <figcaption>Touch icon</figcaption>
          </figure>
        </div>
        <div className="specimen-tile specimen-reveal">
          <Brand key={replay} variant="compact" reveal={replay > 0} />
          <button className="button button--ghost" type="button" onClick={() => setReplay((value) => value + 1)}>
            Replay mark reveal
          </button>
        </div>
      </section>

      <section className="specimen-section" aria-labelledby="usage">
        <h2 id="usage">Interface usage</h2>
        <div className="specimen-lockups">
          <div className="specimen-tile">
            <div className="specimen-nav">
              <Brand variant="navigation" homeLink />
              <nav className="type-nav" aria-label="Specimen navigation"><Link to="/">Home</Link><Link to="/sports">Sports</Link></nav>
            </div>
            <div className="specimen-actions">
              <Link to="/sports" className="button">Explore sports</Link>
              <Link to="/lab" className="button button--ghost">Motion lab</Link>
            </div>
            <div className="specimen-swatches">
              <span className="specimen-swatch specimen-swatch--primary">Primary</span>
              <span className="specimen-swatch specimen-swatch--accent">Secondary</span>
            </div>
          </div>
          <div className="specimen-tile">
            <h3 className="type-h4">Dashboard type sample</h3>
            <p className="type-form-helper">Fictional training figures for type evaluation.</p>
            <dl className="specimen-metrics">
              <div><dt className="type-caption">Interval timer</dt><dd className="type-scoreboard">06:24.58</dd></div>
              <div><dt className="type-caption">Inter comparison</dt><dd className="type-scoreboard specimen-inter">06:24.58</dd></div>
              <div><dt className="type-caption">Sport metadata</dt><dd className="type-metadata">LANE 02 · 400 M</dd></div>
            </dl>
          </div>
        </div>
      </section>

      <section className="specimen-section" aria-labelledby="type-scale">
        <h2 id="type-scale">Type scale</h2>
        <dl className="specimen-types">
          {typeSamples.map(([role, label, example]) => (
            <div key={role}>
              <dt className="type-caption">{label}</dt><dd className={'type-' + role}>{example}</dd>
            </div>
          ))}
        </dl>
        <p className="type-eyebrow">Train. Compete. Excel.</p>
      </section>
    </section>
  );
}
