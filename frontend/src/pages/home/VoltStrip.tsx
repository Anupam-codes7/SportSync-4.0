import { useEffect, useRef, useState } from 'react';
import { Icon } from '../../components/Icon';

const phrases = [
  'Every game. One ecosystem.', 'Find your arena.', 'Train with purpose.', 'Play beyond limits.',
  'Your game. Your journey.', 'Built for every athlete.', 'Discover. Book. Play.', 'Your sporting hub.',
];

export function VoltStrip() {
  const strip = useRef<HTMLElement>(null);
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    const node = strip.current;
    if (!node || !('IntersectionObserver' in window)) return;
    let visible = false;
    const update = () => { node.dataset.visible = String(visible && !document.hidden); };
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      update();
    });
    observer.observe(node);
    document.addEventListener('visibilitychange', update);
    return () => {
      observer.disconnect();
      document.removeEventListener('visibilitychange', update);
    };
  }, []);
  return <section className="volt-strip" ref={strip} aria-label="SportSync campaign" data-paused={paused}>
    <p className="sr-only">{phrases.join(' ')}</p>
    <div className="volt-strip-window" aria-hidden="true"><div className="volt-strip-track">
      {[0, 1].map((copy) => <div className="volt-strip-run" key={copy}>
        {phrases.map((phrase) => <span key={phrase}>{phrase}</span>)}
      </div>)}
    </div><p className="volt-strip-static">{phrases[0]}</p></div>
    <button type="button" onClick={() => setPaused(!paused)} aria-label={paused ? 'Play campaign strip' : 'Pause campaign strip'}>
      <Icon name={paused ? 'play' : 'pause'} />
    </button>
  </section>;
}
