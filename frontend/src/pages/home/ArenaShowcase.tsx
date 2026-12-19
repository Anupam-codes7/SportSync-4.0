import { useState } from 'react';
import { useRequest } from '../../catalogue/useRequest';
import { bookingPath, facilityId, facilityPath, getAvailability, getFacilities, slotTime, type Facility } from '../../facilities/data';
import { bookingDays, dateLabel, localToday, shiftDay, validDay } from '../../facilities/dates';
import { FacilityPhoto } from '../../facilities/Presentation';
import { LandingChoices, LandingError, LandingHeading, LandingLink, useNearSection } from './LandingParts';
import { SportGeometry } from './SportGeometry';

const environments = [['court', 'Courts', 'court'], ['pitch', 'Pitches', 'pitch'], ['pool', 'Pools', 'pool'], ['track', 'Tracks', 'track']] as const;
type Environment = (typeof environments)[number][0];
const facilityIllustrations = new Map([
  ['badminton', ['arena-interior', 'Indoor badminton courts']],
  ['cricket', ['arena-cricket', 'Cricket practice nets']],
  ['football', ['arena-pitch', 'Outdoor football pitch']],
  ['swimming', ['arena-pool', 'Indoor swimming lanes']],
  ['athletics', ['arena-track', 'Outdoor athletics track']],
]);
const loadFacilities = (kind: string, signal: AbortSignal) => kind ? getFacilities('type=' + kind, signal) : Promise.resolve(null);
const loadAvailability = (key: string, signal: AbortSignal) => key ? getAvailability(key, signal) : Promise.resolve(null);
const bookingSteps = [
  ['discover', 'Find a sport', 'search'],
  ['facility', 'Choose a facility', 'venue'],
  ['slot', 'Check a slot', 'calendar'],
  ['review', 'Review & confirm', 'check'],
] as const;

function venueToday(zone: string) {
  try { return localToday(zone); }
  catch { return undefined; }
}

function BookingJourney({ facility }: { facility: Facility }) {
  const today = venueToday(facility.timeZone);
  const lastDay = today ? shiftDay(today, bookingDays) : undefined;
  const [date, setDate] = useState(() => today ? shiftDay(today, 1) : '');
  const day = today && lastDay && validDay(date, today, lastDay) ? date : undefined;
  const [step, setStep] = useState<(typeof bookingSteps)[number][0]>('discover');
  const [selectedTime, setSelectedTime] = useState('');
  const { result, retry } = useRequest(day && step === 'slot' ? facilityPath(facility) + '?' + day : '', loadAvailability);
  const availability = result.state === 'ready' ? result.value : null;
  const timeFormat = { weekday: 'short', day: 'numeric', month: 'short' } as const;
  const slots = availability?.slots.filter((slot) => slot.bookable).slice(0, 3) ?? [];
  return <section className="booking-story" aria-labelledby="booking-story-heading">
    <div className="booking-story-head">
      <div><p className="landing-meta">Booking walkthrough</p><h3 id="booking-story-heading">From discovery to game day.</h3></div>
      <LandingLink to={bookingPath(facility, day)}>Open real booking</LandingLink>
    </div>
    <LandingChoices label="Booking walkthrough steps" options={bookingSteps} value={step} onSelect={setStep} variant="step" />
    <div className="booking-story-panel landing-change" key={step} aria-live="polite">
      {step === 'discover' && <><strong>{facility.sports.map(({ name }) => name).join(', ') || 'Published sports'}</strong>
        <p>Choose a discipline and explore spaces that support it.</p></>}
      {step === 'facility' && <><strong>{facility.name}</strong><p>{facility.venue.name} · {facility.slotMinutes}-minute slots</p></>}
      {step === 'slot' && <>
        {today && <label className="landing-select booking-preview-date">
          Booking date <span>Venue local time</span>
          <input type="date" value={date} min={today} max={lastDay} onChange={(event) => {
            setDate(event.target.value);
            setSelectedTime('');
          }} />
        </label>}
        {day && result.state === 'loading' && <p role="status">Checking published availability…</p>}
        {result.state === 'error' && <LandingError message={result.message} retry={retry} />}
        {availability && <p>{availability.bookableCount > 0 ? `${availability.bookableCount} currently bookable on this date.` : 'No bookable start times were returned for this date.'}</p>}
        {!!slots.length && <LandingChoices label="Choose a time for the preview" options={slots.map((slot) => {
          const time = slotTime(slot.localStartsAt) + '–' + slotTime(slot.localEndsAt);
          return [time, time] as const;
        })} value={selectedTime} onSelect={setSelectedTime} />}
        {!day && <p>{today ? 'Choose a date within the next 30 days to check availability.' : 'Open the booking page to check the venue schedule.'}</p>}
      </>}
      {step === 'review' && <>
        <strong>{day ? `${facility.name} · ${dateLabel(day, timeFormat)}${selectedTime ? ' · ' + selectedTime : ' · Choose a time in booking'}` : facility.name}</strong>
        <p>Real booking checks the slot again before issuing a confirmation. This preview creates no reservation.</p>
      </>}
    </div>
  </section>;
}

export function ArenaShowcase() {
  const [ref, near] = useNearSection();
  const [kind, setKind] = useState<Environment>('court');
  const [selected, select] = useState('');
  const { result, retry } = useRequest(near ? kind : '', loadFacilities);
  const facilities = result.state === 'ready' ? result.value?.entries : undefined;
  const facility = facilities?.find((item) => facilityId(item) === selected) ?? facilities?.[0];
  const illustration = !facility?.image && facility?.sports.map(({ slug }) => facilityIllustrations.get(slug)).find(Boolean);

  return <section className="landing-band landing-band--surface" id="home-arenas" tabIndex={-1} aria-labelledby="arena-showcase-heading" ref={ref}>
    <div className="wrap">
      <LandingHeading id="arena-showcase-heading" label="Facilities & reservations" title="Your arena awaits."
        action={<LandingLink to="/facilities">Explore facilities</LandingLink>}>
        Find the right space, see what you can play there and check when you can book.
      </LandingHeading>
      <LandingChoices label="Sporting environments" options={environments} value={kind} onSelect={(value) => { setKind(value); select(''); }} variant="card" />
      {(!near || result.state === 'loading') && <div className="facility-placeholder">
        {near && <p className="landing-status" role="status">Loading facilities…</p>}
      </div>}
      {result.state === 'error' && <LandingError message={result.message} retry={retry} />}
      {facilities && !facility && <p className="landing-status">No published facilities in this category.</p>}
      {facility && <>
        <div className="facility-editorial">
          <div className="landing-facility-photo landing-change" key={facilityId(facility)}>
            {!illustration ? <FacilityPhoto facility={facility} gallery /> : (
              <figure className="landing-image">
                <picture>
                  <source media="(max-width: 760px)" srcSet={'/media/landing/' + illustration[0] + '-small.webp'} />
                  <img src={'/media/landing/' + illustration[0] + '.webp'} width="1280" height="854"
                    loading="lazy" decoding="async" alt={illustration[1]} />
                </picture>
                <figcaption>Illustration of this facility type</figcaption>
              </figure>
            )}
            <SportGeometry shape={kind === 'track' ? 'oval' : kind} className="facility-photo-geometry" />
          </div>
          <div className="facility-editorial-copy">
            <label className="landing-select">Facility<select value={facilityId(facility)} onChange={(event) => select(event.target.value)}>
              {facilities?.map((item) => <option value={facilityId(item)} key={facilityId(item)}>{item.name}</option>)}
            </select></label>
            <div className="facility-selected" key={facilityId(facility)}>
              <p className="landing-meta">{[facility.venue.name, facility.venue.city, facility.isSynthetic ? 'Demo facility' : ''].filter(Boolean).join(' · ')}</p>
              <h3>{facility.name}</h3>
              <p>{facility.sports.map(({ name }) => name).join(', ') || 'Sports information on the facility page'}</p>
            </div>
            <div className="landing-actions">
              <LandingLink to={bookingPath(facility)} primary>Book this arena</LandingLink>
              <LandingLink to={facilityPath(facility)}>Facility details</LandingLink>
              <LandingLink to="/clubs">Discover clubs</LandingLink>
            </div>
          </div>
        </div>
        <BookingJourney key={facilityId(facility)} facility={facility} />
      </>}
    </div>
  </section>;
}
