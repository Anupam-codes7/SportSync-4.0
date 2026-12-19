import { useEffect, useRef } from 'react';

type CursorState = 'default' | 'cta' | 'sport' | 'media';

const CONTEXT_SELECTOR = '[data-interactive], .sport-card, .discovery-card, .collection-card, .arena-film-rail, video';

function cursorStateFor(target: Element | null): CursorState {
  if (!target) return 'default';
  if (target.closest('[data-cursor="cta"]') || target.matches('[data-cursor="cta"]')) return 'cta';
  if (target.closest('.sport-card, .discovery-card, .collection-card') || target.matches('[data-cursor="sport"]')) return 'sport';
  if (target.closest('.arena-film-rail, video') || target.matches('[data-cursor="media"]')) return 'media';
  return 'default';
}

export function PublicMotion() {
  const pointer = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const media = matchMedia('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)');
    if (!pointer.current) return;
    const marker: HTMLDivElement = pointer.current;
    let frame = 0;
    let active: HTMLElement | null = null;
    let plate: HTMLElement | null = null;
    let updateEffects = false;
    let lx = 0;
    let ly = 0;
    let gx = 0;
    let gy = 0;
    function clear(target: HTMLElement | null, properties: string[]) {
      if (!target) return;
      delete target.dataset.lit;
      for (const property of properties) target.style.removeProperty(property);
    }
    const spotlightProperties = ['--spot-x', '--spot-y', '--pull-x', '--pull-y'];
    const depthProperties = ['--depth-x', '--depth-y'];

    function reset() {
      cancelAnimationFrame(frame);
      frame = 0;
      clear(active, spotlightProperties);
      clear(plate, depthProperties);
      active = plate = null;
      updateEffects = false;
      marker.hidden = true;
      marker.dataset.cursor = 'default';
    }

    function update() {
      frame = 0;
      if (updateEffects) {
        updateEffects = false;
        if (active) {
          const box = active.getBoundingClientRect();
          const x = lx - box.left;
          const y = ly - box.top;
          active.dataset.lit = '';
          active.style.setProperty('--spot-x', x + 'px');
          active.style.setProperty('--spot-y', y + 'px');
          if (active.dataset.interactive === 'cta') {
            active.style.setProperty('--pull-x', Math.max(-5, Math.min(5, (x - box.width / 2) / 15)) + 'px');
            active.style.setProperty('--pull-y', Math.max(-4, Math.min(4, (y - box.height / 2) / 6)) + 'px');
          }
        }
        if (plate) {
          const box = plate.getBoundingClientRect();
          plate.style.setProperty('--depth-x', ((lx - box.left) / box.width - .5) * 12 + 'px');
          plate.style.setProperty('--depth-y', ((ly - box.top) / box.height - .5) * 9 + 'px');
        }
      }
      if (marker.hidden) return;
      const dx = lx - gx;
      const dy = ly - gy;
      if (Math.abs(dx) + Math.abs(dy) < .4) {
        gx = lx;
        gy = ly;
      } else {
        gx += dx * .24;
        gy += dy * .24;
        frame = requestAnimationFrame(update);
      }
      marker.style.transform = `translate3d(${gx}px, ${gy}px, 0)`;
    }

    function move(event: PointerEvent) {
      if (!media.matches || event.pointerType !== 'mouse' || !(event.target instanceof Element)
        || event.target.closest('input, textarea, select, [contenteditable]')) {
        reset(); return;
      }
      const target = event.target.closest<HTMLElement>(CONTEXT_SELECTOR);
      const nextPlate = event.target.closest<HTMLElement>('[data-parallax]');
      if (!target && !nextPlate) { reset(); return; }
      const nextActive = target?.matches('[data-interactive]') ? target : null;
      if (nextActive !== active) {
        clear(active, spotlightProperties);
        active = nextActive;
      }
      if (nextPlate !== plate) {
        clear(plate, depthProperties);
        plate = nextPlate;
      }
      if (marker.hidden) {
        gx = event.clientX;
        gy = event.clientY;
      }
      marker.hidden = !target;
      marker.dataset.cursor = cursorStateFor(target);
      lx = event.clientX;
      ly = event.clientY;
      updateEffects = true;
      if (!frame) frame = requestAnimationFrame(update);
    }
    document.addEventListener('pointermove', move, { passive: true });
    document.addEventListener('pointerleave', reset);
    window.addEventListener('scroll', reset, { passive: true });
    window.addEventListener('blur', reset);
    document.addEventListener('visibilitychange', reset);
    media.addEventListener('change', reset);
    return () => {
      reset();
      document.removeEventListener('pointermove', move);
      document.removeEventListener('pointerleave', reset);
      window.removeEventListener('scroll', reset);
      window.removeEventListener('blur', reset);
      document.removeEventListener('visibilitychange', reset);
      media.removeEventListener('change', reset);
    };
  }, []);
  return (
    <div ref={pointer} className="public-pointer" hidden aria-hidden="true" data-cursor="default">
      <div className="cursor-ring" aria-hidden="true" />
      <div className="cursor-hub" aria-hidden="true">EXPLORE ↗</div>
    </div>
  );
}
