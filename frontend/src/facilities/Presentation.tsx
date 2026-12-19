import { useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../components/Icon';
import { bookingPath, facilityId, facilityPath, type Facility, typeLabel } from './data';

const photos: Record<string, { file: string; alt: string; position: string }> = {
  football: { file: 'football-catalogue', alt: 'Football players on an outdoor pitch', position: '53% 58%' },
  badminton: { file: 'badminton-catalogue', alt: 'Badminton player on an indoor court', position: '54% 42%' },
  swimming: { file: 'swimming-catalogue', alt: 'A swimmer training in a lap pool', position: '52% 48%' },
  athletics: { file: 'athletics-detail', alt: 'Athletes jogging on a stadium track', position: '58% 59%' },
};

export function FacilityPhoto({ facility, gallery = false, decorative = false }: {
  facility: Facility; gallery?: boolean; decorative?: boolean;
}) {
  const photo = facility.sports.map(({ slug }) => Object.hasOwn(photos, slug) ? photos[slug] : undefined).find(Boolean);
  const editorial = !facility.image && photo;
  const candidate = facility.image ?? (editorial ? '/media/editorial/' + editorial.file + '.webp' : null);
  const [failed, setFailed] = useState<string>();
  const source = candidate !== failed ? candidate : null;
  const caption = editorial || (source && facility.isSynthetic) ? 'Illustrative sports photography' : null;
  return <figure className="facility-photo" aria-hidden={decorative || undefined}>
    {source && <img src={source} alt={decorative ? '' : facility.imageAlt ?? (editorial ? editorial.alt : '')}
      srcSet={editorial ? `/media/editorial/${editorial.file}-small.webp 640w, ${source} 1440w` : undefined}
      sizes={editorial ? '(max-width: 760px) 94vw, 55vw' : undefined}
      draggable={gallery ? false : undefined}
      onError={() => setFailed(source)}
      loading={gallery ? 'lazy' : 'eager'} decoding="async" fetchPriority={gallery ? 'low' : 'high'}
      style={editorial ? { objectPosition: editorial.position } : undefined} />}
    {!decorative && (caption || !source) && <figcaption>{caption || 'Facility photography unavailable'}</figcaption>}
  </figure>;
}

const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
export function wallTime(minutes: number) {
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`;
}
export function OperatingHours({ facility }: { facility: Facility }) {
  return <dl className="facility-hours">
    {weekdays.map((weekday, index) => {
      const periods = facility.operatingHours.filter((period) => period.weekday === index);
      return <div key={weekday}><dt>{weekday}</dt><dd>{periods.length
        ? periods.map((period) => `${wallTime(period.opensMinute)}–${wallTime(period.closesMinute)}`).join(', ') : 'Closed'}</dd></div>;
    })}
  </dl>;
}
export function FacilityFacts({ facility }: { facility: Facility }) {
  return <dl className="facility-facts">
    <div><dt>Facility type</dt><dd>{typeLabel(facility.type)}</dd></div>
    <div><dt>Participant capacity</dt><dd>{facility.participantCapacity} people</dd></div>
    <div><dt>Sports</dt><dd>{facility.sports.length ? facility.sports.map(({ name }) => name).join(', ') : 'None listed'}</dd></div>
    <div><dt>Slot duration</dt><dd>{facility.slotMinutes} min</dd></div>
  </dl>;
}

function Controls({ previous, next, index, count, label }: {
  previous: () => void; next: () => void; index: number; count: number; label: string;
}) {
  return <div className="facility-controls">
    <button type="button" className="button button--ghost" aria-label={`Previous ${label}`} onClick={previous} disabled={index === 0}>
      <span className="facility-arrow-back"><Icon name="arrow" /></span>
    </button>
    <span className="facility-counter" aria-live="polite">{index + 1} / {count}</span>
    <button type="button" className="button button--ghost" aria-label={`Next ${label}`} onClick={next}
      disabled={index === count - 1}><Icon name="arrow" /></button>
  </div>;
}

function keyIndex(key: string, position: number, count: number) {
  if (key === 'ArrowLeft' || key === 'ArrowUp') return Math.max(0, position - 1);
  if (key === 'ArrowRight' || key === 'ArrowDown') return Math.min(count - 1, position + 1);
  if (key === 'Home') return 0;
  if (key === 'End') return count - 1;
}

export function ArenaNavigator({ entries, index, choose }: {
  entries: Facility[]; index: number; choose: (index: number) => void;
}) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const active = entries[index];
  const path = facilityPath(active);
  const select = (position: number, focus = false) => {
    choose(position);
    const target = buttons.current[position];
    if (focus) target?.focus();
    const strip = target?.parentElement;
    if (target && strip && strip.scrollWidth > strip.clientWidth) {
      strip.scrollLeft += target.getBoundingClientRect().left - strip.getBoundingClientRect().left;
    }
  };
  function onKey(event: KeyboardEvent, position: number) {
    const target = keyIndex(event.key, position, entries.length);
    if (target === undefined) return;
    event.preventDefault();
    select(target, true);
  }
  return <section className="arena-facility" aria-labelledby="arena-facility-heading">
    <div className="facility-section-heading">
      <h2 id="arena-facility-heading">Arena Navigator</h2>
      <Controls label="facility" index={index} count={entries.length}
        previous={() => select(index - 1)} next={() => select(index + 1)} />
    </div>
    <div className="arena-facility-layout">
      <div className="arena-facility-rail">
        <svg viewBox="0 0 100 400" preserveAspectRatio="none" className="arena-facility-tracks" aria-hidden="true">
          <path d="M9 0 Q86 200 9 400 M19 0 Q96 200 19 400 M29 0 Q106 200 29 400" />
          <path key={index} className="arena-facility-light" pathLength="1" d="M19 0 Q96 200 19 400" />
        </svg>
        <div className="arena-facility-tabs" role="tablist" aria-label="Select a facility">
          {entries.map((entry, position) => <button type="button" role="tab" id={`facility-tab-${position}`}
            aria-selected={position === index} aria-controls="arena-facility-panel" tabIndex={position === index ? 0 : -1}
            key={facilityId(entry)} style={{ '--arc': Math.sin(position / Math.max(1, entries.length - 1) * Math.PI) } as CSSProperties}
            ref={(element) => { buttons.current[position] = element; }} onClick={() => select(position)}
            onKeyDown={(event) => onKey(event, position)}>
            <span>{entry.name}</span><small>{entry.venue.name}</small>
          </button>)}
        </div>
      </div>
      <div className="arena-facility-panel" role="tabpanel" id="arena-facility-panel"
        aria-labelledby={`facility-tab-${index}`} tabIndex={0}>
        <FacilityPhoto key={facilityId(active)} facility={active} />
        <div className="arena-facility-copy" key={path}>
          <p className="facility-kicker">{active.venue.name}{active.isSynthetic ? ' · Demo facility' : ''}</p>
          <h3>{active.name}</h3>
          <p>{active.description}</p>
          <FacilityFacts facility={active} />
          {active.amenities.length > 0 && <p><strong>Amenities</strong> · {active.amenities.join(', ')}</p>}
          <details><summary>Weekly operating hours</summary><OperatingHours facility={active} /></details>
          <div className="facility-actions">
            <Link className="button" to={path}>View facility <Icon name="diagonal" /></Link>
            <Link className="button button--ghost" to={path + '#availability'}>Check availability</Link>
            <Link to={bookingPath(active)}>Book facility <Icon name="diagonal" /></Link>
          </div>
        </div>
      </div>
    </div>
  </section>;
}

export function CinematicGallery({ entries, index, choose }: {
  entries: Facility[]; index: number; choose: (index: number) => void;
}) {
  const gesture = useRef<{ id: number; x: number; y: number } | undefined>(undefined);
  const drag = useRef(false);
  const active = entries[index];
  const navigate = (position: number) => choose(Math.max(0, Math.min(entries.length - 1, position)));
  function onPointerUp(event: PointerEvent) {
    const start = gesture.current;
    gesture.current = undefined;
    if (!start || start.id !== event.pointerId) return;
    const distance = event.clientX - start.x;
    if (Math.abs(distance) > 48 && Math.abs(distance) > Math.abs(event.clientY - start.y)) {
      drag.current = true;
      navigate(index + (distance < 0 ? 1 : -1));
    }
  }
  return <section className="cinematic-facility" aria-labelledby="cinematic-facility-heading" aria-roledescription="carousel">
    <div className="facility-section-heading">
      <h2 id="cinematic-facility-heading">Facility gallery</h2>
      <Controls label="gallery image" index={index} count={entries.length}
        previous={() => navigate(index - 1)} next={() => navigate(index + 1)} />
    </div>
    <div className="facility-gallery-stage" tabIndex={0} role="group" aria-label="Gallery slides"
      onKeyDown={(event) => {
        const target = keyIndex(event.key, index, entries.length);
        if (target !== undefined) { event.preventDefault(); navigate(target); }
      }} onPointerDown={(event) => {
        if (!event.isPrimary || event.button !== 0) return;
        drag.current = false;
        gesture.current = { id: event.pointerId, x: event.clientX, y: event.clientY };
      }} onPointerUp={onPointerUp} onPointerCancel={() => { gesture.current = undefined; }}
      onClickCapture={(event) => {
        if (drag.current && event.detail > 0) { event.preventDefault(); event.stopPropagation(); }
        drag.current = false;
      }}>
      {entries.map((entry, position) => {
        const offset = position - index;
        if (Math.abs(offset) > 1) return null;
        return <div key={facilityId(entry)} className="facility-slide" data-offset={offset}
          aria-hidden={offset !== 0 || undefined} aria-roledescription={offset === 0 ? 'slide' : undefined}
          role="group" aria-label={offset === 0 ? `${index + 1} of ${entries.length}` : undefined}>
          <FacilityPhoto facility={entry} gallery decorative={offset !== 0} />
          {offset === 0 && <div className="facility-slide-copy">
            <p className="facility-kicker">{active.sports.map(({ name }) => name).join(' · ') || typeLabel(active.type)}</p>
            <h3>{active.name}</h3>
            <Link to={facilityPath(active)} className="button">Explore facility <Icon name="diagonal" /></Link>
            <Link to={bookingPath(active)} className="button button--ghost">Book facility</Link>
          </div>}
        </div>;
      })}
    </div>
  </section>;
}
