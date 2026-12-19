import { useRef, useState, type FormEvent, type ReactNode } from 'react';
import { IdentityError } from '../identity/api';
import { levels, saveCoaching, statuses, type Qualification, type StaffCoach, type StaffOptions, type StaffProgramme, type Status } from './api';

type Workflow = {
  path: string; csrf: string; creating?: boolean;
  saved: (result: { reference: string; inScope?: boolean }, message: string) => void;
};
type Choice = { id: number; name: string };
const from = (data: FormData, name: string) => String(data.get(name) ?? '');
const selectedIds = (data: FormData, name: string) => data.getAll(name).map(Number);

export function useCoachingSave({ path, csrf, creating, saved }: Workflow) {
  const locked = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<IdentityError>();
  async function save(values: object, message = 'Changes saved.') {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setError(undefined);
    try {
      saved(await saveCoaching(path, csrf, creating ? 'POST' : 'PATCH', values), message);
    } catch (failure) {
      setError(failure instanceof IdentityError ? failure : new IdentityError('Coaching services are temporarily unavailable.'));
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }
  return { busy, error, save };
}

const fieldLabels: Record<string, string> = {
  accountId: 'Coach account', displayName: 'Professional name', portrait: 'Portrait path', biography: 'Biography',
  focus: 'Coaching focus', philosophy: 'Coaching philosophy', experienceYears: 'Experience', primarySport: 'Primary sport',
  specializations: 'Additional sports', venue: 'Venue', venues: 'Venue assignments', qualifications: 'Qualifications',
  name: 'Programme name', sport: 'Sport', description: 'Description', objectives: 'Objectives', audience: 'Audience',
  level: 'Skill level', durationMinutes: 'Duration', coaches: 'Coaches', facilities: 'Facilities', status: 'Publication',
};

function Feedback({ error }: { error?: IdentityError }) {
  if (!error) return null;
  const fields = Object.entries(error.fields);
  return <div className="coaching-form-feedback" role="alert"><p>{error.message}</p>
    {fields.length > 0 && <ul>{fields.map(([field, messages]) =>
      <li key={field}><strong>{fieldLabels[field] ?? field}</strong> — {messages.join(' ')}</li>)}</ul>}
  </div>;
}

function Checkboxes({ name, title, choices, selected, empty }: {
  name: string; title: string; choices: Choice[]; selected: number[]; empty: string;
}) {
  return <fieldset><legend>{title}</legend>
    {choices.length ? <div className="coaching-choices">{choices.map((item) =>
      <label key={item.id}><input type="checkbox" name={name} value={item.id} defaultChecked={selected.includes(item.id)} />{item.name}</label>)}</div>
      : <p className="coaching-notice">{empty}</p>}
  </fieldset>;
}

function ChoiceList({ name, title, value, onChange, choices }: {
  name: string; title: string; value: number; onChange: (value: number) => void; choices: Choice[];
}) {
  return <label>{title}<select name={name} required value={value || ''} onChange={(event) => onChange(Number(event.target.value))}>
    <option value="">Choose an option</option>{choices.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
  </select></label>;
}

function Paragraph({ name, title, value, max }: { name: string; title: string; value?: string; max: number }) {
  return <label>{title}<textarea name={name} defaultValue={value} maxLength={max} /></label>;
}

function Publication({ status, busy, save }: { status: Status; busy: boolean; save: (status: Status, message: string) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  return <fieldset><legend>Publication</legend>
    <p>Current status <strong>{statuses[status]}</strong></p>
    <p className="coaching-notice">Publication actions apply to the saved record. Save any edits first.</p>
    <div className="coaching-actions">
      {status === 'draft' ? <button type="button" className="button button--ghost" disabled={busy}
        onClick={() => save('published', 'Record published.')}>Publish</button>
        : <button type="button" className="button button--ghost" disabled={busy}
          onClick={() => save('draft', 'Record unpublished.')}>Unpublish</button>}
      <button type="button" className="button button--ghost" disabled={busy} onClick={() => dialog.current?.showModal()}>Archive</button>
    </div>
    <dialog ref={dialog} aria-label="Archive record">
      <h2>Archive this record?</h2><p>Archiving preserves the record and its saved relationships. The record becomes read-only.</p>
      <div className="coaching-actions">
        <button type="button" className="button button--ghost" autoFocus onClick={() => dialog.current?.close()}>Cancel</button>
        <button type="button" className="button" onClick={() => { dialog.current?.close(); save('archived', 'Record archived.'); }}>Confirm archive</button>
      </div>
    </dialog>
  </fieldset>;
}

function useQualifications(initial: Qualification[]) {
  const [values, setValues] = useState(initial.map((item, index) => ({ ...item, key: index })));
  const nextKey = useRef(initial.length);
  function update(key: number, field: keyof Qualification, value: string) {
    setValues((current) => current.map((item) => item.key === key ? { ...item, [field]: value } : item));
  }
  return {
    values,
    rows: <fieldset><legend>Qualifications</legend>
      {values.map((item, index) => <div className="coaching-qualification" key={item.key}>
        <label>Qualification {index + 1}<input value={item.title} maxLength={120} required onChange={(event) => update(item.key, 'title', event.target.value)} /></label>
        <label>Issuer {index + 1}<input value={item.issuer} maxLength={120} onChange={(event) => update(item.key, 'issuer', event.target.value)} /></label>
        <button type="button" className="button button--ghost" aria-label={`Remove qualification ${index + 1}`}
          onClick={() => setValues((current) => current.filter((row) => row.key !== item.key))}>Remove</button>
      </div>)}
      <button type="button" className="button button--ghost" disabled={values.length >= 20} onClick={() => {
        const key = nextKey.current++;
        setValues((current) => [...current, { key, title: '', issuer: '' }]);
      }}>Add qualification</button>
    </fieldset>,
  };
}

function ProfessionalText({ coach }: { coach?: StaffCoach }) {
  return <>
    <Paragraph name="biography" title="Biography" max={2000} value={coach?.biography} />
    <Paragraph name="focus" title="Coaching focus" max={600} value={coach?.focus} />
    <Paragraph name="philosophy" title="Coaching philosophy" max={1000} value={coach?.philosophy} />
  </>;
}

function professionalValues(data: FormData) {
  return { biography: from(data, 'biography'), focus: from(data, 'focus'), philosophy: from(data, 'philosophy') };
}

function Editor({ title, children, action, submit, onSubmit }: {
  title: string; children: ReactNode; action: ReturnType<typeof useCoachingSave>;
  submit: string; onSubmit: (data: FormData) => void;
}) {
  const handle = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onSubmit(new FormData(event.currentTarget));
  };
  return <form className="coaching-editor" onSubmit={handle}>
    <h2>{title}</h2><Feedback error={action.error} />{children}
    <div><button className="button" disabled={action.busy}>{action.busy ? 'Saving…' : submit}</button></div>
  </form>;
}

export function CoachEditor({ coach, options, workflow }: { coach?: StaffCoach; options: StaffOptions; workflow: Workflow }) {
  const action = useCoachingSave(workflow);
  const [account, setAccount] = useState(0);
  const [sport, setSport] = useState(coach?.primarySport.id ?? 0);
  const qualifications = useQualifications(coach?.qualifications ?? []);
  const currentVenues = coach?.venues.map((venue) => venue.id) ?? [];
  const availableVenues = coach?.eligibleVenueIds ?? options.candidates.find((candidate) => candidate.id === account)?.venues ?? [];
  const venues = options.venues.filter((venue) => availableVenues.includes(venue.id) || currentVenues.includes(venue.id));
  const shared = coach !== undefined && !coach.editable;
  if (coach?.status === 'archived') return <p className="coaching-message">Archived profiles are read-only.</p>;
  const venueFields = <Checkboxes name="venues" title="Venue assignments" choices={venues} selected={currentVenues}
    empty="Choose an existing coach account to show eligible venues." />;
  if (shared) return <Editor title="Manage venue assignments" action={action} submit="Save venue assignments"
    onSubmit={(data) => void action.save({ venues: selectedIds(data, 'venues') })}>
    <p>This profile is shared. You can manage assignments in your venues.</p>{venueFields}
  </Editor>;
  function submit(data: FormData) {
    void action.save({
      ...(!coach && { accountId: account }),
      displayName: from(data, 'displayName'), portrait: from(data, 'portrait'), experienceYears: Number(from(data, 'experienceYears')),
      primarySport: sport, specializations: selectedIds(data, 'specializations').filter((id) => id !== sport),
      venues: selectedIds(data, 'venues'), ...professionalValues(data),
      qualifications: qualifications.values.map(({ title, issuer }) => ({ title, issuer })),
    }, coach ? 'Coach profile saved.' : 'Coach profile created as a draft.');
  }
  return <Editor title={coach ? 'Edit coach profile' : 'New coach profile'} action={action} submit={coach ? 'Save coach profile' : 'Create draft profile'} onSubmit={submit}>
    {!coach && <ChoiceList name="accountId" title="Coach account" value={account} onChange={setAccount} choices={options.candidates} />}
    {!coach && options.candidates.length === 0 && <p>There are no eligible unprofiled coach accounts in your venues.</p>}
    <div className="coaching-form-grid">
      <label>Professional name<input name="displayName" defaultValue={coach?.displayName} required maxLength={120} /></label>
      <label>Experience in years<input name="experienceYears" type="number" required min={0} max={80} defaultValue={coach?.experienceYears} /></label>
      <ChoiceList name="primarySport" title="Primary sport" value={sport} onChange={setSport} choices={options.sports} />
      <label>Bundled portrait path<input name="portrait" placeholder="/media/coach.webp" defaultValue={coach?.portrait} maxLength={240} /></label>
    </div>
    <Checkboxes name="specializations" title="Additional sport specializations" choices={options.sports.filter((item) => item.id !== sport)}
      selected={coach?.specializations.map((item) => item.id) ?? []} empty="No other sports are available." />
    {venueFields}<ProfessionalText coach={coach} />{qualifications.rows}
    {coach && <Publication status={coach.status} busy={action.busy} save={(status, message) => void action.save({ status }, message)} />}
  </Editor>;
}

export function SelfEditor({ coach, workflow }: { coach: StaffCoach; workflow: Workflow }) {
  const action = useCoachingSave(workflow);
  if (!coach.editable) return <p className="coaching-message">Archived profiles are read-only.</p>;
  return <Editor title="Edit professional information" action={action} submit="Save professional information"
    onSubmit={(data) => void action.save(professionalValues(data), 'Professional information saved.')}>
    <ProfessionalText coach={coach} />
  </Editor>;
}

export function ProgrammeEditor({ programme, options, coaches, workflow }: {
  programme?: StaffProgramme; options: StaffOptions; coaches: StaffCoach[]; workflow: Workflow;
}) {
  const action = useCoachingSave(workflow);
  const [venue, setVenue] = useState(programme?.venue.id ?? 0);
  const [sport, setSport] = useState(programme?.sport.id ?? 0);
  const availableSports = options.venues.find((item) => item.id === venue)?.sports ?? [];
  const facilities = options.facilities.filter((item) => item.venue === venue && item.sports.includes(sport));
  const compatibleCoaches = coaches.filter((item) => item.status !== 'archived' && item.eligibleVenueIds.includes(venue)
    && item.venues.some((itemVenue) => itemVenue.id === venue)
    && (item.primarySport.id === sport || item.specializations.some((specialization) => specialization.id === sport)));
  if (programme?.status === 'archived') return <p className="coaching-message">Archived programmes are read-only.</p>;
  return <Editor title={programme ? 'Edit training programme' : 'New training programme'} action={action}
    submit={programme ? 'Save programme' : 'Create draft programme'} onSubmit={(data) => {
      void action.save({
        name: from(data, 'name'), description: from(data, 'description'), objectives: from(data, 'objectives'),
        audience: from(data, 'audience'), level: from(data, 'level'), venue, sport,
        durationMinutes: from(data, 'durationMinutes') ? Number(from(data, 'durationMinutes')) : null,
        coaches: selectedIds(data, 'coaches'), facilities: selectedIds(data, 'facilities'),
      }, programme ? 'Training programme saved.' : 'Training programme created as a draft.');
    }}>
    <div className="coaching-form-grid">
      <label>Programme name<input name="name" required maxLength={120} defaultValue={programme?.name} /></label>
      <ChoiceList name="venue" title="Venue" value={venue} choices={options.venues} onChange={(value) => { setVenue(value); setSport(0); }} />
      <ChoiceList name="sport" title="Sport" value={sport} choices={options.sports.filter((item) => availableSports.includes(item.id))} onChange={setSport} />
      <label>Skill level<select name="level" defaultValue={programme?.level ?? 'beginner'}>{Object.entries(levels).map(([key, title]) =>
        <option value={key} key={key}>{title}</option>)}</select></label>
      <label>Duration in minutes (optional)<input type="number" name="durationMinutes" min={1} max={525600} defaultValue={programme?.durationMinutes ?? ''} /></label>
    </div>
    <Paragraph name="description" title="Description" max={2000} value={programme?.description} />
    <Paragraph name="objectives" title="Coaching objectives" max={1000} value={programme?.objectives} />
    <Paragraph name="audience" title="Intended audience" max={600} value={programme?.audience} />
    <Checkboxes name="coaches" title="Assigned coaches" choices={compatibleCoaches.map((item) => ({ id: item.id, name: item.displayName }))}
      selected={programme?.coaches.map((item) => item.id) ?? []} empty="No compatible coaches for this venue and sport." />
    <Checkboxes name="facilities" title="Facilities" choices={facilities}
      selected={programme?.facilities.map((item) => item.id) ?? []} empty="No compatible facilities for this venue and sport." />
    {programme && <Publication status={programme.status} busy={action.busy} save={(status, message) => void action.save({ status }, message)} />}
  </Editor>;
}
