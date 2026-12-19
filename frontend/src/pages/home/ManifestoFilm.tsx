import { useCallback, useEffect, useRef, useState } from 'react';
import { Icon } from '../../components/Icon';
import { usePlaybackPolicy, type VideoPreference } from './CinematicMedia';

const film = '/media/landing/manifesto';

export function ManifestoFilm() {
  const stage = useRef<HTMLElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const attempt = useRef(0);
  const [preference, setPreference] = useState<VideoPreference>('auto');
  const [playback, setPlayback] = useState<'poster' | 'loading' | 'playing' | 'paused' | 'unavailable'>('poster');
  const { conserve, inView, ready, reduced, visible } = usePlaybackPolicy(stage);
  const canPlay = visible && inView;
  const active = playback === 'playing' || playback === 'loading';

  const start = useCallback((manual = false) => {
    const node = video.current;
    if (!node || !node.paused) return;
    const webm = film + '.webm';
    const mp4 = film + '.mp4';
    const previous = node.getAttribute('src');
    const source = manual && node.error ? (previous === webm ? mp4 : webm)
      : previous || (node.canPlayType('video/webm; codecs="vp9"') ? webm : mp4);
    if (source !== previous) node.src = source;
    const current = ++attempt.current;
    node.muted = true;
    setPlayback('loading');
    void node.play().catch(() => {
      if (current === attempt.current) setPlayback('unavailable');
    });
  }, []);

  const pause = useCallback(() => {
    attempt.current += 1;
    video.current?.pause();
    setPlayback(current => current === 'playing' || current === 'loading' ? 'paused' : current);
  }, []);

  useEffect(() => {
    if (!canPlay || preference === 'pause' || (preference === 'auto' && (reduced || conserve))) {
      pause();
    } else if (ready && playback !== 'unavailable') {
      start();
    }
  }, [canPlay, conserve, pause, playback, preference, ready, reduced, start]);

  function toggle() {
    if (active) {
      setPreference('pause');
      pause();
    } else {
      setPreference('play');
      if (canPlay) start(true);
    }
  }

  return <figure ref={stage} className="manifesto-film">
    <div className="manifesto-film-frame">
      <picture>
        <source media="(max-width: 620px)" srcSet={film + '-poster-small.webp'} />
        <img src={film + '-poster.webp'} alt="" width={960} height={540} loading="lazy" decoding="async" />
      </picture>
      <video ref={video} aria-hidden="true" muted loop playsInline preload="none" data-playing={playback === 'playing'}
        onPlaying={event => { if (!event.currentTarget.paused) setPlayback('playing'); }}
        onError={() => setPlayback('unavailable')} />
      <button type="button" className="manifesto-film-control" onClick={toggle}>
        <Icon name={active ? 'pause' : 'play'} size={16} />
        <span>{active ? 'Pause montage' : 'Play montage'}</span>
      </button>
    </div>
    <figcaption>Illustrative sports footage</figcaption>
    {playback === 'unavailable' && <span className="sr-only" role="status">Montage unavailable. Play again to retry.</span>}
  </figure>;
}
