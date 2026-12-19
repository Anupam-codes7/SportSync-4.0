import { useCallback, useEffect, useRef, useState } from 'react';
import type { ReactNode, RefObject } from 'react';
import { Icon } from '../../components/Icon';
import type { SceneMedia } from './arenaMedia';

export type VideoPreference = 'auto' | 'play' | 'pause';
type Playback = 'poster' | 'loading' | 'playing' | 'paused' | 'blocked' | 'error';
type NetworkPreferences = EventTarget & { saveData?: boolean; effectiveType?: string };

export function usePlaybackPolicy(stage: RefObject<HTMLElement | null>) {
  const [inView, setInView] = useState(false);
  const [policy, setPolicy] = useState({ small: true, reduced: false, conserve: false, visible: false, ready: false });

  useEffect(() => {
    const node = stage.current;
    if (!node) return;
    const small = matchMedia('(max-width: 760px)');
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    const network = (navigator as Navigator & { connection?: NetworkPreferences }).connection;
    const update = () => {
      setPolicy({
        small: small.matches,
        reduced: reduced.matches,
        conserve: Boolean(network?.saveData) || ['slow-2g', '2g', '3g'].includes(network?.effectiveType ?? ''),
        visible: document.visibilityState === 'visible',
        ready: document.readyState === 'complete',
      });
    };
    const observer = typeof IntersectionObserver === 'undefined'
      ? undefined : new IntersectionObserver(([entry]) => setInView(entry.intersectionRatio >= .2), { threshold: .2 });
    if (observer) observer.observe(node);
    else setInView(true);
    small.addEventListener('change', update);
    reduced.addEventListener('change', update);
    network?.addEventListener('change', update);
    document.addEventListener('visibilitychange', update);
    window.addEventListener('load', update);
    update();
    return () => {
      observer?.disconnect();
      small.removeEventListener('change', update);
      reduced.removeEventListener('change', update);
      network?.removeEventListener('change', update);
      document.removeEventListener('visibilitychange', update);
      window.removeEventListener('load', update);
    };
  }, [stage]);

  return { ...policy, inView };
}

interface Props {
  scene?: SceneMedia;
  stage: RefObject<HTMLElement | null>;
  preference: VideoPreference;
  setPreference: (preference: VideoPreference) => void;
  children: ReactNode;
  artwork: ReactNode;
  caption: ReactNode;
}

export function CinematicMedia({ scene, stage, preference, setPreference, children, artwork, caption }: Props) {
  const video = useRef<HTMLVideoElement>(null);
  const attempt = useRef(0);
  const [playback, setPlayback] = useState<Playback>('poster');
  const [hasFrame, setHasFrame] = useState(false);
  const { small, reduced, conserve, visible, ready, inView } = usePlaybackPolicy(stage);
  const canRun = visible && inView && !reduced;
  const requested = scene?.foreground
    ? preference === 'play' && playback !== 'poster'
    : preference === 'play' || (preference === 'auto' && !small && !conserve);
  const manualRetry = playback === 'blocked' || playback === 'error';

  const stop = useCallback(() => {
    attempt.current += 1;
    video.current?.pause();
  }, []);

  const start = useCallback((manual = false) => {
    const node = video.current;
    if (!node || !scene) return;
    const webm = node.canPlayType('video/webm; codecs="vp9"');
    const url = webm ? (small ? scene.mobile : scene.desktop) : scene.compatible;
    if (!manual && !node.paused && node.getAttribute('src') === url) return;
    if (node.getAttribute('src') !== url || node.error) {
      setHasFrame(false);
      node.src = url;
    }
    const current = ++attempt.current;
    node.muted = true;
    setPlayback('loading');
    void node.play().catch((error: DOMException) => {
      if (current !== attempt.current || error.name === 'AbortError') return;
      setPlayback(error.name === 'NotAllowedError' ? 'blocked' : 'error');
      setHasFrame(false);
    });
  }, [scene, small]);

  useEffect(() => {
    if (!scene || !canRun || !requested || manualRetry) {
      stop();
      return;
    }
    if (preference === 'auto' && !ready) return;
    const delay = preference === 'auto' && !video.current?.getAttribute('src') ? 400 : 0;
    const timer = window.setTimeout(start, delay);
    return () => window.clearTimeout(timer);
  }, [scene, canRun, manualRetry, preference, ready, requested, start, stop]);

  useEffect(() => {
    const node = video.current;
    return () => {
      attempt.current += 1;
      if (!node) return;
      node.pause();
      node.removeAttribute('src');
      node.load();
    };
  }, [scene]);

  const active = playback === 'playing' || playback === 'loading';
  const action = active ? 'Pause' : playback === 'error' ? 'Retry' : 'Play';
  function togglePlayback() {
    if (active) {
      stop();
      setPlayback('paused');
      setPreference('pause');
    } else {
      setPreference('play');
      start(true);
    }
  }

  return (
    <>
      <div className="arena-plate">
        <div className="arena-image-mask">
          <div className="arena-image-depth">
            {children}
            {scene && <video className="arena-video" ref={video} aria-hidden="true" tabIndex={-1}
              data-playback={playback} data-frame={hasFrame && !reduced}
              muted playsInline loop preload="none"
              onPlaying={(event) => {
                if (event.currentTarget.paused) return;
                setHasFrame(true);
                setPlayback('playing');
              }}
              onPause={() => setPlayback((current) => current === 'playing' || current === 'loading' ? 'paused' : current)}
              onError={() => { setPlayback('error'); setHasFrame(false); }} />}
          </div>
        </div>
        {artwork}
      </div>
      <div className="arena-film-rail">
        <p className="arena-caption">{caption}</p>
        {scene && !reduced && (
          <button type="button" className="arena-motion-button" onClick={togglePlayback}>
            <Icon name={active ? 'pause' : 'play'} size={16} />
            <span>{action} film</span>
          </button>
        )}
      </div>
    </>
  );
}
