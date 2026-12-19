import { useEffect, useRef, useState } from 'react';
import { Icon } from '../../components/Icon';

export function SportTicker({ words }: { words: readonly string[] }) {
  const [paused, setPaused] = useState(false);
  const [visible, setVisible] = useState(false);
  const ticker = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = ticker.current;
    if (!node || !('IntersectionObserver' in window)) return;
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return <div className="ticker" ref={ticker}>
    <p className="sr-only">{words.join(', ')}</p>
    <div className="ticker-window" aria-hidden="true">
      <div className="ticker-track" data-paused={paused} data-visible={visible}>
        {[0, 1].map((row) => <div key={row} className="ticker-half">
          {words.map((word) => <span className="ticker-item" key={word}>
            <span className="ticker-word">{word}</span>
            <Icon name="diagonal" size={15} />
          </span>)}
        </div>)}
      </div>
    </div>
    <button type="button" aria-label={paused ? 'Resume ticker' : 'Pause ticker'} onClick={() => setPaused(!paused)}>
      <Icon name={paused ? 'play' : 'pause'} />
    </button>
  </div>;
}
