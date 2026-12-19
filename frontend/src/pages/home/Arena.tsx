import { Link } from 'react-router-dom';
import { Icon } from '../../components/Icon';
import { KineticHeading } from '../../components/KineticHeading';
import { AthleteComposition } from './AthleteComposition';
import { KineticArenaBackground } from './KineticArenaBackground';
import './arena.css';

export function Arena({ sportsCount, categoryCount }: { sportsCount?: number; categoryCount?: number }) {
  return (
    <section className="hero" aria-labelledby="hero-title">
      <div className="arena-frame">
        <KineticArenaBackground />
        <div className="wrap hero-inner">
          <div className="hero-copy">
            <KineticHeading id="hero-title" lines={['Every game.', 'One ecosystem.']} />
            <p className="hero-intro">Find your sport, book an arena and train with a coach. Join club events and track your progress in one place.</p>
            <div className="hero-actions">
              <Link to="/facilities" className="button" data-interactive="cta"><span>Find your arena</span><Icon name="diagonal" /></Link>
              <Link to="/#home-ecosystem" className="hero-secondary"><span>Explore SportSync</span><Icon name="arrow" /></Link>
            </div>
            <div className="arena-facts-slot">{sportsCount !== undefined && categoryCount !== undefined && <dl className="arena-facts">
              <div><dt>Published sports</dt><dd>{sportsCount}</dd></div>
              <div><dt>Sport categories</dt><dd>{categoryCount}</dd></div>
            </dl>}</div>
          </div>
          <AthleteComposition />
        </div>
      </div>
    </section>
  );
}
