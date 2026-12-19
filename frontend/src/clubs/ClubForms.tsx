import type { FormEvent } from 'react';
import { useState } from 'react';
import { getSportArtwork } from '../catalogue/sportArtwork';
import { useRequest } from '../catalogue/useRequest';
import { facilityTypes } from '../facilities/data';
import { Icon } from '../components/Icon';
import { loadSports, RequestNotice } from './PublicClubs';
import { clubRequest, type ClubImage, type FacilityDraft, type Hours, type Profile, type ScheduleException } from './api';

const profileLabels: Record<Exclude<keyof Profile, 'sports'>, string> = {
  name: 'Public club name', description: 'Club description', email: 'Public contact email', phone: 'Public phone',
  address: 'Street address', locality: 'Locality', city: 'City', state: 'State', pin: 'PIN or postal code',
  country: 'Country', timeZone: 'Venue timezone',
};

export const identityFields = ['name', 'description', 'email', 'phone'] as const;
export const locationFields = ['address', 'locality', 'city', 'state', 'pin', 'country', 'timeZone'] as const;

export function ProfileFields({ values, fields, change }: {
  values: Profile; fields: readonly Exclude<keyof Profile, 'sports'>[]; change: (next: Profile) => void;
}) {
  return <div className="club-fields">{fields.map(key => <label key={key}>{profileLabels[key]}
    {key === 'description' ? <textarea rows={4} maxLength={1200} value={values[key]} onChange={event => change({ ...values, [key]: event.target.value })} /> :
      <input type={key === 'email' ? 'email' : key === 'phone' ? 'tel' : 'text'} value={values[key]}
        onChange={event => change({ ...values, [key]: event.target.value })} />}
  </label>)}</div>;
}

export function SportsPicker({ value, change, allowed }: { value: string[]; change: (items: string[]) => void; allowed?: string[] }) {
  const { result, retry } = useRequest('', loadSports);
  const [query, setQuery] = useState('');
  const [discipline, setDiscipline] = useState('');
  if (result.state === 'loading') return <p role="status">Loading published sports…</p>;
  if (result.state === 'error') return <RequestNotice message={result.message} retry={retry} />;
  const entries = result.value.sports.filter(sport => (!allowed || allowed.includes(sport.slug))
    && (!discipline || sport.category === discipline) && sport.name.toLowerCase().includes(query.trim().toLowerCase()));
  const toggle = (slug: string) => change(value.includes(slug) ? value.filter(item => item !== slug) : [...value, slug]);
  return <fieldset className="club-fieldset">
    <legend>{allowed ? 'Facility sports' : 'Supported sports'}</legend>
    {!allowed && <div className="club-filters">
      <label>Search sports<input type="search" value={query} onChange={e => setQuery(e.target.value)} /></label>
      <label>Discipline<select value={discipline} onChange={e => setDiscipline(e.target.value)}>
        <option value="">All disciplines</option>{result.value.categories.map(item => <option key={item}>{item}</option>)}
      </select></label>
    </div>}
    <p role="status">{value.length} selected</p>
    {entries.length === 0 && <p>No sports match the current selection.</p>}
    <div className={allowed ? 'sport-checks' : 'club-sport-grid'}>
      {entries.map(sport => {
        const artwork = getSportArtwork(sport, 'discovery');
        return <label key={sport.slug}>
          {!allowed && <img src={artwork.src} srcSet={artwork.srcSet} sizes="180px" alt="" loading="lazy" />}
          <span><input type="checkbox" checked={value.includes(sport.slug)} onChange={() => toggle(sport.slug)} />{sport.name}</span>
        </label>;
      })}
    </div>
  </fieldset>;
}

export const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
export const exceptionLabels: Record<ScheduleException['kind'], string> = {
  closure: 'Closed all day', maintenance: 'Maintenance all day', special_hours: 'Special opening hours',
};
const timeText = (minutes: number) => String(Math.floor(minutes / 60)).padStart(2, '0') + ':' + String(minutes % 60).padStart(2, '0');
const parseTime = (value: string) => value.split(':').reduce((minutes, unit) => minutes * 60 + Number(unit), 0);

function WeeklySchedule({ value, change }: { value: Hours[]; change: (next: Hours[]) => void }) {
  function update(index: number, next: Hours) {
    change(value.map((row, position) => position === index ? next : row));
  }
  return <fieldset className="club-fieldset">
    <legend>Venue-local operating hours</legend>
    {value.map((row, index) => <div className="club-hours" key={index}>
      <label>Day<select value={row.weekday} onChange={e => update(index, { ...row, weekday: Number(e.target.value) })}>
        {weekdays.map((day, dayIndex) => <option key={day} value={dayIndex}>{day}</option>)}
      </select></label>
      <label>Opens<input type="time" value={timeText(row.opens)} onChange={e => update(index, { ...row, opens: parseTime(e.target.value) })} /></label>
      <label>Closes<input type="time" value={timeText(row.closes === 1440 ? 0 : row.closes)}
        onChange={e => update(index, { ...row, closes: parseTime(e.target.value) || 1440 })} /></label>
      <button type="button" className="button button--ghost" onClick={() => change(value.filter((_, position) => position !== index))}
        aria-label={'Remove opening period ' + (index + 1)}>Remove</button>
    </div>)}
    <p className="club-muted">For midnight closing, enter 00:00.</p>
    <div className="club-actions">
      <button type="button" className="button button--ghost" onClick={() => change([...value, { weekday: 0, opens: 480, closes: 1200 }])}>Add opening period</button>
      {!value.length && <button type="button" className="button button--ghost"
        onClick={() => change(weekdays.map((_, weekday) => ({ weekday, opens: 480, closes: 1200 })))}>Use 08:00–20:00 every day</button>}
    </div>
  </fieldset>;
}

function DraftExceptions({ values, change }: { values: ScheduleException[]; change: (next: ScheduleException[]) => void }) {
  function update(index: number, next: ScheduleException) {
    change(values.map((row, position) => position === index ? next : row));
  }
  return <fieldset className="club-fieldset">
    <legend>Date-specific availability</legend>
    {values.map((row, index) => <fieldset className="club-fieldset" key={index}>
      <legend>Exception {index + 1}</legend>
      <div className="club-fields">
        <label>Venue-local date<input type="date" value={row.date} max="2100-01-01"
          onChange={event => update(index, { ...row, date: event.target.value })} /></label>
        <label>Availability<select value={row.kind} onChange={event => {
          const kind = event.target.value as ScheduleException['kind'];
          update(index, kind === 'special_hours' ? { date: row.date, kind, opens: 480, closes: 1200 } : { date: row.date, kind });
        }}>{Object.entries(exceptionLabels).map(([kind, label]) => <option value={kind} key={kind}>{label}</option>)}</select></label>
        {row.kind === 'special_hours' && <>
          <label>Opens<input type="time" value={timeText(row.opens ?? 480)}
            onChange={event => update(index, { ...row, opens: parseTime(event.target.value) })} /></label>
          <label>Closes<input type="time" value={timeText(row.closes === 1440 ? 0 : row.closes ?? 1200)}
            onChange={event => update(index, { ...row, closes: parseTime(event.target.value) || 1440 })} /></label>
        </>}
      </div>
      <button type="button" className="button button--ghost" onClick={() => change(values.filter((_, position) => position !== index))}>
        Remove exception
      </button>
    </fieldset>)}
    <button type="button" className="button button--ghost" disabled={values.length >= 28}
      onClick={() => change([...values, { date: '', kind: 'closure' }])}>Add date exception</button>
  </fieldset>;
}

export function FacilityFields({ values, change, sports, schedule = false, draftSchedule = false }: {
  values: FacilityDraft; change: (next: FacilityDraft) => void; sports: string[]; schedule?: boolean; draftSchedule?: boolean;
}) {
  if (schedule) return <>
    <WeeklySchedule value={values.hours} change={hours => change({ ...values, hours })} />
    {draftSchedule && <DraftExceptions values={values.exceptions ?? []} change={exceptions => change({ ...values, exceptions })} />}
  </>;
  return <>
    <div className="club-fields">
      <label>Facility name<input value={values.name} maxLength={120} onChange={e => change({ ...values, name: e.target.value })} /></label>
      <label>Facility type<select value={values.type} onChange={e => change({ ...values, type: e.target.value })}>
        {facilityTypes.map(([key, label]) => <option value={key} key={key}>{label}</option>)}
      </select></label>
      <label>Setting<select value={values.setting} onChange={e => change({ ...values, setting: e.target.value })}>
        <option value="indoor">Indoor</option><option value="outdoor">Outdoor</option><option value="mixed">Mixed</option>
      </select></label>
      <label>Participant capacity<input type="number" min={1} max={10000} value={values.capacity} onChange={e => change({ ...values, capacity: Number(e.target.value) })} /></label>
      <label>Slot duration in minutes<input type="number" min={5} max={240} value={values.slotMinutes} onChange={e => change({ ...values, slotMinutes: Number(e.target.value) })} /></label>
      <label>Facility description<textarea maxLength={400} value={values.description} onChange={e => change({ ...values, description: e.target.value })} /></label>
      <label className="club-inline"><input type="checkbox" checked={values.published} onChange={e => change({ ...values, published: e.target.checked })} />Publish facility when eligible</label>
    </div>
    <SportsPicker allowed={sports} value={values.sports} change={selected => change({ ...values, sports: selected })} />
  </>;
}

export function ImageUpload({ reference, slot, label, csrf, initial, onSaved }: {
  reference: string; slot: string; label: string; csrf: string; initial?: ClubImage;
  onSaved?: (slot: string, image: ClubImage) => void;
}) {
  const [image, setImage] = useState(initial);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await clubRequest<ClubImage>('club-owner/applications/' + reference + '/media/' + slot + '/',
        { method: 'POST', csrf, data: new FormData(event.currentTarget) });
      setImage({ ...result, url: result.url + '?revision=' + Date.now() });
      onSaved?.(slot, result);
      setNotice(label + ' saved.');
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return <form className="club-card club-upload" onSubmit={save}>
    <h3>{label}</h3>
    {image && <img src={image.url} alt={image.alt} />}
    <label>{label} file<input type="file" accept="image/jpeg,image/png,image/webp" name="image" required /></label>
    <label>Image description<input name="alt" maxLength={180} required defaultValue={image?.alt} /></label>
    <button className="button button--ghost" disabled={busy}><Icon name="diagonal" />{busy ? 'Uploading…' : 'Upload photo'}</button>
    {notice && <p role="status">{notice}</p>}{error && <p role="alert">{error}</p>}
  </form>;
}
