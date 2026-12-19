import { useEffect, useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { SportRetry } from '../catalogue/SportStatus';
import { Icon } from '../components/Icon';
import {
  bookingPath, facilityId, facilityPageSize, facilityPath, facilityTypes, getAvailability, getFacilities, getFacility, slotState,
  getFilterOptions, getRelated, getVenue, getVenues, type Facility,
} from '../facilities/data';
import { localToday, shiftDay, validDay } from '../facilities/dates';
import { ArenaNavigator, CinematicGallery, FacilityFacts, FacilityPhoto, OperatingHours } from '../facilities/Presentation';
import './facility-discovery.css';

function Pending({ message }: { message: string }) {
  return <div className="facility-pending"><p role="status">{message}</p><span aria-hidden="true" /></div>;
}
function Failure({ message, retry, focusId }: { message: string; retry: () => void; focusId?: string }) {
  return <div className="facility-notice"><p role="alert">{message}</p><SportRetry retry={retry} focusId={focusId} /></div>;
}
function CatalogueHeader({ title, description, label }: { title: string; description: string; label: string }) {
  return <header className="facility-intro">
    <p className="eyebrow">{label}</p><h1>{title}</h1><p>{description}</p>
    <svg viewBox="0 0 900 180" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">
      <path d="M475 190 640 65Q700 17 789 17H900 M510 190 663 74Q726 27 807 27H900 M545 190 687 83Q749 37 829 37H900" />
    </svg>
  </header>;
}

function PageControls({ offset, step, count, move }: { offset: number; step: number; count: number; move: (offset: number) => void }) {
  if (step >= count && offset === 0) return null;
  return <div className="facility-pagination">
    <button type="button" className="button button--ghost" disabled={!offset} onClick={() => move(Math.max(0, offset - step))}>Previous page</button>
    <button type="button" className="button button--ghost" disabled={offset + step >= count} onClick={() => move(offset + step)}>Next page</button>
  </div>;
}
function queryOffset(values: URLSearchParams) {
  const offset = Number(values.get('offset') || 0);
  return Number.isSafeInteger(offset) && offset > 0 ? offset : 0;
}
function Results({ entries, selected, choose }: { entries: Facility[]; selected: string | null; choose: (id: string) => void }) {
  const [gallery, setGallery] = useState(0);
  const index = Math.max(0, entries.findIndex((entry) => facilityId(entry) === selected));
  return <>
    <ArenaNavigator entries={entries} index={index} choose={(position) => choose(facilityId(entries[position]))} />
    <CinematicGallery entries={entries} index={gallery} choose={setGallery} />
    <details className="facility-result-list">
      <summary>All facilities on this page</summary>
      <ul>{entries.map((entry) => <li key={facilityId(entry)}><Link to={facilityPath(entry)}>{entry.name}</Link>
        <span>{entry.venue.name}</span><Link to={bookingPath(entry)} aria-label={`Book ${entry.name}`}>Book</Link>
      </li>)}</ul>
    </details>
  </>;
}

function Discovery() {
  const [params, setParams] = useSearchParams();
  const query = new URLSearchParams();
  for (const name of ['venue', 'sport', 'type', 'q']) {
    const value = params.get(name)?.trim();
    if (value) query.set(name, value.slice(0, name === 'q' ? 100 : 50));
  }
  const offset = queryOffset(params);
  if (offset) query.set('offset', String(offset));
  const key = query.toString();
  const request = useRequest(key, getFacilities);
  const options = useRequest('', getFilterOptions);
  const filters = options.result.state === 'ready' ? options.result.value : undefined;
  const clear = () => setParams({});
  function update(name: string, value: string) {
    const next = new URLSearchParams(query);
    if (value) next.set(name, value);
    else next.delete(name);
    if (name !== 'offset') next.delete('offset');
    setParams(next);
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    update('q', String(new FormData(event.currentTarget).get('q') ?? '').trim());
  }
  const selectedVenue = query.get('venue') ?? '';
  const selectedSport = query.get('sport') ?? '';
  const selectedType = query.get('type') ?? '';
  return <div className="facility-page wrap">
    <CatalogueHeader label="SportSync venues" title="Find your arena." description="Explore facilities by venue and sport, then check when they’re scheduled to open." />
    <div className="facility-filter-panel">
      <form className="facility-search" onSubmit={submit}>
        <label htmlFor="facility-search">Search facilities</label>
        <div><input key={query.get('q')} id="facility-search" name="q" type="search" maxLength={100} defaultValue={query.get('q') ?? ''}
          placeholder="Facility, sport or amenity" /><button className="button" type="submit">Search</button></div>
      </form>
      <div className="facility-filter-fields">
        <label>Venue<select value={selectedVenue} onChange={(event) => update('venue', event.target.value)}>
          <option value="">All venues</option>
          {selectedVenue && !filters?.venues.some((entry) => entry.slug === selectedVenue) && <option value={selectedVenue}>{selectedVenue}</option>}
          {filters?.venues.map((entry) => <option key={entry.slug} value={entry.slug}>{entry.name}</option>)}
        </select></label>
        <label>Sport<select value={selectedSport} onChange={(event) => update('sport', event.target.value)}>
          <option value="">All sports</option>
          {selectedSport && !filters?.sports.some((entry) => entry.slug === selectedSport) && <option value={selectedSport}>{selectedSport}</option>}
          {filters?.sports.map((entry) => <option key={entry.slug} value={entry.slug}>{entry.name}</option>)}
        </select></label>
        <label>Facility type<select value={selectedType} onChange={(event) => update('type', event.target.value)}>
          <option value="">All types</option>
          {selectedType && !facilityTypes.some(([value]) => value === selectedType) && <option value={selectedType}>{selectedType}</option>}
          {facilityTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
      </div>
      <div className="facility-filter-footer">
        <Link to="/venues">Browse venues <Icon name="diagonal" /></Link>
        {key && <button type="button" className="facility-link-button" onClick={clear}>Clear filters</button>}
      </div>
      {options.result.state === 'error' && <Failure message={options.result.message} retry={options.retry} />}
    </div>
    <section id="facility-results" tabIndex={-1} aria-label="Facility results" className="facility-results">
      {request.result.state === 'loading' && <Pending message="Loading facilities…" />}
      {request.result.state === 'error' && <Failure message={request.result.message} retry={request.retry} focusId="facility-results" />}
      {request.result.state === 'ready' && <>
        <p className="facility-result-count" role="status">{request.result.value.count} {request.result.value.count === 1 ? 'facility' : 'facilities'}</p>
        {request.result.value.entries.length ? <Results key={key} entries={request.result.value.entries} selected={params.get('pick')}
          choose={(id) => {
            const next = new URLSearchParams(query);
            next.set('pick', id);
            setParams(next);
          }} /> : <div className="facility-notice">
          <h2>No facilities found</h2><p>{key ? 'Try a different search or clear the filters.' : 'Published facilities will appear here.'}</p>
          {key && <button type="button" className="button" onClick={clear}>Clear search and filters</button>}
        </div>}
        <PageControls offset={offset} step={facilityPageSize} count={request.result.value.count} move={(position) => {
          document.getElementById('facility-results')?.focus();
          update('offset', position ? String(position) : '');
        }} />
      </>}
    </section>
  </div>;
}

function AvailabilityPanel({ facility }: { facility: Facility }) {
  let today: string | undefined;
  try {
    today = localToday(facility.timeZone);
  } catch {
    // Keep facility details available when this browser cannot resolve the venue zone.
  }
  return <section id="availability" className="facility-availability" tabIndex={-1} aria-labelledby="facility-availability-title">
    <div className="facility-section-heading"><h2 id="facility-availability-title">Explore availability</h2></div>
    {today
      ? <AvailabilityCalendar facility={facility} min={today} />
      : <p role="alert">The venue’s time zone is unavailable. The schedule cannot be displayed.</p>}
  </section>;
}

function AvailabilityCalendar({ facility, min }: { facility: Facility; min: string }) {
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const max = shiftDay(min, 90);
  const requested = params.get('date');
  const expired = requested !== null && requested < min;
  const valid = !requested || validDay(requested, min, max);
  const day = valid && requested ? requested : min;
  const request = useRequest(facilityPath(facility) + '?' + day, getAvailability);
  function choose(value: string) {
    const next = new URLSearchParams(params);
    next.set('date', value);
    navigate({ pathname: location.pathname, search: '?' + next.toString(), hash: location.hash });
  }
  const result = request.result.state === 'ready' ? request.result.value : undefined;
  const localTimes = new Map<string, number>();
  result?.slots.forEach((slot) => {
    const start = slot.localStartsAt.slice(11, 16);
    localTimes.set(start, (localTimes.get(start) ?? 0) + 1);
  });
  return <>
    <p>Times are shown in the venue’s time zone ({facility.timeZone}). The booking window is 30 days. Availability is checked again when you confirm.</p>
    <div className="facility-date-control">
      <button type="button" className="button button--ghost" disabled={day <= min} onClick={() => choose(shiftDay(day, -1))} aria-label="Previous date">
        <span className="facility-arrow-back"><Icon name="arrow" /></span>
      </button>
      <label>Venue-local date<input type="date" value={day} min={min} max={max} onChange={(event) => {
        if (event.target.value) choose(event.target.value);
      }} /></label>
      <button type="button" className="button button--ghost" disabled={day >= max} onClick={() => choose(shiftDay(day, 1))} aria-label="Next date"><Icon name="arrow" /></button>
    </div>
    {!valid && <p role="status" className="facility-date-notice">{expired
      ? 'That date has passed. Showing today in the venue’s time zone.'
      : 'Choose a date up to 90 days ahead. Showing today in the venue’s time zone.'}</p>}
    <div className="facility-slot-stage" aria-busy={request.result.state === 'loading'}>
      {request.result.state === 'loading' && <p role="status">Loading schedule…</p>}
      {request.result.state === 'error' && <Failure message={request.result.message} retry={request.retry} focusId="availability" />}
      {result && <>
        {result.status === 'closed' && <p role="status">This facility is closed on the selected date.</p>}
        {result.status === 'no_slots' && <p role="status">No eligible slots remain on this date. Choose another date.</p>}
        {result.status === 'available' && <>
          <p role="status">{result.bookableCount} bookable of {result.slots.length} schedule-eligible slots · {facility.slotMinutes} min</p>
          <ul className="facility-slots">{result.slots.map((slot) => {
            const start = slot.localStartsAt.slice(11, 16);
            return <li key={slot.startsAt}><time dateTime={slot.startsAt}>{start}</time><span aria-hidden="true">–</span>
              <span className="sr-only"> to </span><time dateTime={slot.endsAt}>{slot.localEndsAt.slice(11, 16)}</time>
              {(localTimes.get(start) ?? 0) > 1 && <span className="facility-slot-offset">UTC{slot.localStartsAt.slice(-6)}</span>}
              <span className="facility-slot-offset">{slotState(slot)}</span>
            </li>;
          })}</ul>
        </>}
        {day === min && <p className="facility-past-note">Elapsed times are excluded from today’s slots.</p>}
      </>}
    </div>
    <Link className="button" to={bookingPath(facility, day)}>Book this facility <Icon name="diagonal" /></Link>
  </>;
}

function Related({ venue, exclude }: { venue: string; exclude?: string }) {
  const request = useRequest(venue, getRelated);
  const entries = request.result.state === 'ready' ? request.result.value.entries.filter((entry) => entry.slug !== exclude) : [];
  return <section className="facility-related" id="venue-facilities" tabIndex={-1}>
    <div className="facility-section-heading"><h2>{exclude ? 'More at this venue' : 'Facilities at this venue'}</h2>
      <Link to={'/facilities?venue=' + encodeURIComponent(venue)}>Browse facility list <Icon name="diagonal" /></Link></div>
    {request.result.state === 'loading' && <p role="status">Loading facilities…</p>}
    {request.result.state === 'error' && <Failure message={request.result.message} retry={request.retry} focusId="venue-facilities" />}
    {request.result.state === 'ready' && (!entries.length ? <p>No {exclude ? 'other ' : ''}published facilities listed.</p> :
      <ul>{entries.map((entry) => <li key={entry.slug}><Link to={facilityPath(entry)}>{entry.name} <Icon name="diagonal" /></Link></li>)}</ul>)}
  </section>;
}

function FacilityDetail({ path }: { path: string }) {
  const { hash } = useLocation();
  const request = useRequest(path, getFacility);
  const facility = request.result.state === 'ready' ? request.result.value : null;
  useEffect(() => {
    if (facility && hash === '#availability') {
      const section = document.getElementById('availability');
      section?.scrollIntoView();
      section?.focus({ preventScroll: true });
    }
  }, [facility, hash]);
  return <div className="facility-page facility-detail-page wrap">
    <Link className="facility-back" to="/facilities"><span className="facility-arrow-back"><Icon name="arrow" /></span> All facilities</Link>
    {request.result.state === 'loading' && <Pending message="Loading facility…" />}
    {request.result.state === 'error' && <Failure message={request.result.message} retry={request.retry} />}
    {request.result.state === 'ready' && !facility && <div className="facility-notice"><h1>Facility unavailable</h1><p>Browse published facilities to find another location.</p></div>}
    {facility && <>
      <div className="facility-detail-hero">
        <div className="facility-detail-copy">
          <p className="facility-kicker">{facility.isSynthetic ? 'Demo facility' : 'Facility'}</p>
          <h1>{facility.name}</h1>
          <Link to={'/venues/' + encodeURIComponent(facility.venue.slug)}>{facility.venue.name} <Icon name="diagonal" /></Link>
          <p>{facility.description}</p>
          <FacilityFacts facility={facility} />
          <a className="button" href="#availability">Check availability <Icon name="diagonal" /></a>
        </div>
        <FacilityPhoto facility={facility} />
      </div>
      <div className="facility-detail-body">
        <section className="facility-information">
          <h2>Weekly operating hours</h2><OperatingHours facility={facility} />
          <h2>Amenities</h2>
          {facility.amenities.length ? <ul className="facility-amenities">{facility.amenities.map((item, index) => <li key={item + index}>{item}</li>)}</ul> : <p>No amenities listed.</p>}
        </section>
        <AvailabilityPanel facility={facility} />
      </div>
      <Related venue={facility.venue.slug} exclude={facility.slug} />
    </>}
  </div>;
}

function VenuesPage() {
  const [params, setParams] = useSearchParams();
  const offset = queryOffset(params);
  const request = useRequest(String(offset), getVenues);
  return <div className="facility-page wrap">
    <CatalogueHeader title="Explore venues." label="SportSync venues" description="Find published venues and see the sports and facilities they offer." />
    <Link className="facility-back" to="/facilities">Browse all facilities <Icon name="diagonal" /></Link>
    {request.result.state === 'loading' && <Pending message="Loading venues…" />}
    {request.result.state === 'error' && <Failure message={request.result.message} retry={request.retry} />}
    {request.result.state === 'ready' && <>
      {request.result.value.entries.length ? <ul className="facility-venues-list">
        {request.result.value.entries.map((entry) => <li key={entry.slug}>
          <div><p className="facility-kicker">{entry.isSynthetic ? 'Demo venue' : 'SportSync venue'}</p>
            <h2>{entry.name}</h2><p>{entry.description}</p></div>
          <Link className="button" to={'/venues/' + encodeURIComponent(entry.slug)}>View venue <Icon name="diagonal" /></Link>
        </li>)}
      </ul> : <p className="facility-notice">No published venues on this page.</p>}
      <PageControls offset={offset} step={50} count={request.result.value.count}
        move={(position) => setParams(position ? { offset: String(position) } : {})} />
    </>}
  </div>;
}

function VenueDetail({ slug }: { slug: string }) {
  const request = useRequest(slug, getVenue);
  return <div className="facility-page wrap">
    <Link className="facility-back" to="/venues"><span className="facility-arrow-back"><Icon name="arrow" /></span> All venues</Link>
    {request.result.state === 'loading' && <Pending message="Loading venue…" />}
    {request.result.state === 'error' && <Failure message={request.result.message} retry={request.retry} />}
    {request.result.state === 'ready' && (request.result.value ? <>
      <CatalogueHeader title={request.result.value.name} label={request.result.value.isSynthetic ? 'Demo venue' : 'SportSync venue'}
        description={request.result.value.description} />
      <p className="venue-sports">{request.result.value.sports.map((sport) => sport.name).join(' · ')}</p>
      <Related venue={request.result.value.slug} />
    </> : <div className="facility-notice"><h1>Venue unavailable</h1><p>Browse the published venue list.</p></div>)}
  </div>;
}

export default function FacilityDiscovery() {
  const { venueSlug, facilitySlug } = useParams();
  const location = useLocation();
  if (venueSlug && facilitySlug) {
    const path = '/venues/' + encodeURIComponent(venueSlug) + '/facilities/' + encodeURIComponent(facilitySlug);
    return <FacilityDetail key={path} path={path} />;
  }
  if (venueSlug) return <VenueDetail slug={venueSlug} />;
  return location.pathname.toLowerCase().startsWith('/venues') ? <VenuesPage /> : <Discovery />;
}
