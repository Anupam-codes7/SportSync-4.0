import { useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, Navigate, useLocation, useNavigate, useParams } from 'react-router-dom';
import { useIdentity } from '../identity/Session';
import { useRequest } from '../catalogue/useRequest';
import { ClubHeading, RequestNotice } from './PublicClubs';
import { OwnerBookingCancellation, OwnerMemberships } from './OwnerOperations';
import { FacilityFields, ImageUpload, ProfileFields, SportsPicker, exceptionLabels, identityFields, locationFields, weekdays } from './ClubForms';
import { blankFacility, clubRequest, statusNames, type Application, type ClubImage, type Draft, type FacilityDraft, type Profile, type Workspace } from './api';

const emptyDraft: Draft = {
  name: '', legalName: '', ownerName: '', ownerPhone: '', description: '', email: '', phone: '', address: '',
  city: '', locality: '', state: '', pin: '', country: 'India', timeZone: 'Asia/Kolkata', sports: [], facilities: [],
};
const steps = ['Owner account', 'Club identity', 'Location', 'Supported sports', 'Facilities', 'Operating hours', 'Media', 'Review'];
const mine = (_: string, signal: AbortSignal) => clubRequest<{ applications: Application[] }>('club-owner/applications/', { signal });
const applicationsForReview = (_: string, signal: AbortSignal) => clubRequest<{ applications: Application[]; next: string | null }>('club-review/?' + _, { signal });
const detail = (reference: string, signal: AbortSignal) => clubRequest<Application>('club-owner/applications/' + reference + '/', { signal });
const reviewDetail = (reference: string, signal: AbortSignal) => clubRequest<Application>('club-review/' + reference + '/', { signal });
const workspace = (slug: string, signal: AbortSignal) => clubRequest<Workspace>('club-owner/workspaces/' + slug + '/', { signal });

function Gate({ children, review = false }: { children: ReactNode; review?: boolean }) {
  const location = useLocation();
  const { session, loading, error, refresh } = useIdentity();
  if (loading) return <p role="status">Checking your account…</p>;
  if (!session) return error ? <RequestNotice message={error} retry={() => void refresh()} /> : null;
  if (!session.user?.emailVerified) return <Navigate replace to={(session.user ? '/verify-email' : '/login') + '?next=' + encodeURIComponent(location.pathname)} />;
  if (review && !session.user.isPlatformSuperadmin) return <p role="alert">Platform administrator access is required.</p>;
  return children;
}

function ApplicationsList() {
  const { session } = useIdentity();
  const { result, retry } = useRequest('', mine);
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function create() {
    setError(''); setBusy(true);
    try {
      const app = await clubRequest<Application>('club-owner/applications/', { method: 'POST', csrf: session?.csrfToken });
      navigate('/club-owner/applications/' + app.reference);
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return <>
    <ClubHeading title="Your clubs." eyebrow="Club management">Apply for a new club or open an approved workspace.</ClubHeading>
    <div className="club-actions"><button className="button" disabled={busy} onClick={() => void create()}>{busy ? 'Creating draft…' : 'Start a club application'}</button>
      <Link className="button button--ghost" to="/account">Athlete and staff account</Link></div>
    {error && <p role="alert">{error}</p>}
    {result.state === 'loading' && <p role="status">Loading applications…</p>}
    {result.state === 'error' && <RequestNotice message={result.message} retry={retry} />}
    {result.state === 'ready' && <>
      {result.value.applications.length === 0 && <p>Your club applications will appear here.</p>}
      <div className="club-grid">{result.value.applications.map(app => <article className="club-card" key={app.reference}>
        <p className="club-status">{statusNames[app.status]}</p><h2>{app.name || 'Untitled club'}</h2>
        <div className="club-actions">
          <Link className="text-link" to={'/club-owner/applications/' + app.reference}>Open application</Link>
          {app.status === 'approved' && app.venue && <Link className="button" to={'/club-owner/' + app.venue}>Manage club</Link>}
        </div>
      </article>)}</div>
    </>}
  </>;
}

export function ClubOwner() {
  return <div className="wrap clubs-page"><Gate><ApplicationsList /></Gate></div>;
}

function ApplicationSummary({ app, values }: { app: Application; values: Partial<Draft> }) {
  return <div className="club-summary">
    <dl>
      {([
        ['Club name', values.name], ['Business name', values.legalName], ['Applicant name', values.ownerName],
        ['Verified account contact', values.ownerPhone], ['Public contacts', [values.email, values.phone].filter(Boolean).join(' · ')],
        ['Location', [values.address, values.locality, values.city, values.state, values.pin, values.country].filter(Boolean).join(', ')],
        ['Venue timezone', values.timeZone], ['Supported sports', values.sports?.join(', ')],
      ]).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value || 'Still needed'}</dd></div>)}
    </dl>
    {values.description && <p>{values.description}</p>}
    <h3>Facilities</h3>
    {values.facilities?.length ? <ul className="club-list">{values.facilities.map((facility, index) =>
      <li key={index}><strong>{facility.name || 'Unnamed facility'}</strong> · {facility.type} · {facility.setting} · {facility.capacity} people
        <p>{facility.sports.join(', ')} · {facility.slotMinutes}-minute slots · {facility.published ? 'Publish when approved' : 'Keep unpublished'}</p>
        <p>{facility.hours.map(row => weekdays[row.weekday]).join(', ') || 'Operating hours still needed'}</p>
        {facility.exceptions?.map((row, index) => <p key={index}>{row.date || 'Date required'} · {exceptionLabels[row.kind]}</p>)}
      </li>)}</ul> : <p>Add a facility and its operating hours.</p>}
    {app.images && Object.values(app.images).length > 0 && <div className="club-grid club-media-review">
      {Object.values(app.images).map(image => <figure key={image.url}><img src={image.url} alt={image.alt} /><figcaption>{image.alt}</figcaption></figure>)}
    </div>}
  </div>;
}

function History({ app }: { app: Application }) {
  if (!app.history?.length) return null;
  return <section className="club-section"><h2>Application history</h2>
    <ol className="club-list">{app.history.map((row, i) => <li key={row.at + i}>{statusNames[row.status]}
      {' · '}<time dateTime={row.at}>{new Date(row.at).toLocaleDateString()}</time>{row.note && <p>{row.note}</p>}</li>)}</ol>
  </section>;
}

function ApplicationEditor({ record }: { record: Application }) {
  const { session } = useIdentity();
  const [app, setApp] = useState(record);
  const [draft, setDraft] = useState<Draft>(() => ({ ...emptyDraft,
    ownerName: [session?.user?.firstName,session?.user?.lastName].filter(Boolean).join(' '), ...record.draft,
    facilities: (record.draft.facilities ?? []).map(facility => ({ ...blankFacility, ...facility })),
  }));
  const [step, setStep] = useState(0);
  const stepHeading = useRef<HTMLHeadingElement>(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const editable = ['draft', 'changes'].includes(app.status);
  const api = 'club-owner/applications/' + app.reference + '/';

  async function save(submit = false) {
    if (busy) return;
    setBusy(true); setError(''); setNotice('');
    try {
      const saved = await clubRequest<Application>(api, { method: 'PATCH', csrf: session?.csrfToken, data: { version: app.version, draft } });
      setApp(saved);
      if (submit) {
        const submitted = await clubRequest<Application>(api, { method: 'POST', csrf: session?.csrfToken, data: { version: saved.version } });
        setApp(submitted); setNotice('Submitted for platform review.');
      } else setNotice('Draft saved.');
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function select(next: number) {
    setStep(next);
    requestAnimationFrame(() => stepHeading.current?.focus());
  }

  function changeFacility(index: number, value: FacilityDraft) {
    setDraft({ ...draft, facilities: draft.facilities.map((row, i) => i === index ? value : row) });
  }

  function rememberImage(slot: string, image: ClubImage) {
    setApp(current => ({ ...current, images: { ...current.images, [slot]: image } }));
  }

  return <>
    <ClubHeading title={draft.name || 'Register your club.'} eyebrow="Club application">{statusNames[app.status]}</ClubHeading>
    <Link className="text-link" to="/club-owner">Your clubs</Link>
    {editable ? <>
      <nav className="club-steps club-application-steps" aria-label="Application steps">
        {steps.map((name, index) => <button type="button" className="button button--ghost" key={name}
          aria-current={step === index ? 'step' : undefined} onClick={() => select(index)}>
          <span className="club-step-number" aria-hidden="true">{index + 1}</span>{name}
        </button>)}
      </nav>
      <section className="club-card club-step-panel" key={step}
        aria-labelledby="club-step-title">
        <p className="club-muted">Step {step + 1} of {steps.length}</p>
        <h2 tabIndex={-1} ref={stepHeading} id="club-step-title">{steps[step]}</h2>
        {step === 0 && <div className="club-fields">
          <p>Verified account · {session?.user?.email}</p>
          <label>Owner name<input value={draft.ownerName} onChange={e => setDraft({ ...draft, ownerName: e.target.value })} /></label>
          <label>Owner phone<input type="tel" value={draft.ownerPhone} onChange={e => setDraft({ ...draft, ownerPhone: e.target.value })} /></label>
        </div>}
        {step === 1 && <>
          <label>Business name<input value={draft.legalName} onChange={e => setDraft({ ...draft, legalName: e.target.value })} /></label>
          <ProfileFields values={draft} fields={identityFields} change={profile => setDraft({ ...draft, ...profile })} />
        </>}
        {step === 2 && <ProfileFields values={draft} fields={locationFields} change={profile => setDraft({ ...draft, ...profile })} />}
        {step === 3 && <SportsPicker value={draft.sports} change={sports => setDraft({ ...draft, sports })} />}
        {(step === 4 || step === 5) && <>
          {draft.facilities.map((facility, index) => <fieldset className="club-fieldset" key={index}>
            <legend>{step === 5 ? facility.name || 'Unnamed facility' : 'Facility ' + (index + 1)}</legend>
            <FacilityFields values={facility} change={value => changeFacility(index, value)} sports={draft.sports} schedule={step === 5} draftSchedule />
            {step === 4 && <button className="button button--ghost" onClick={() => setDraft({
              ...draft, facilities: draft.facilities.filter((_, i) => i !== index),
            })}>Remove draft facility</button>}
          </fieldset>)}
          {step === 4 && <button type="button" className="button button--ghost" onClick={() => setDraft({
            ...draft, facilities: [...draft.facilities, { ...blankFacility, clientKey: crypto.randomUUID().replaceAll('-', '') }],
          })}>Add facility</button>}
          {step === 5 && !draft.facilities.length && <p>Add a facility before setting operating hours.</p>}
        </>}
        {step === 6 && <>
          <p>Save the draft before adding photos to newly added facilities.</p>
          <div className="club-grid">
            <ImageUpload csrf={session?.csrfToken ?? ''} label="Club logo" slot="logo" reference={app.reference} initial={app.images?.logo} onSaved={rememberImage} />
            <ImageUpload csrf={session?.csrfToken ?? ''} label="Club cover photo" slot="cover" reference={app.reference} initial={app.images?.cover} onSaved={rememberImage} />
            {app.draft.facilities?.filter(item => item.clientKey && draft.facilities.some(facility => facility.clientKey === item.clientKey))
              .map(item => <ImageUpload key={item.clientKey} csrf={session?.csrfToken ?? ''} label={'Photo for ' + (item.name || 'draft facility')}
                slot={'draft-' + item.clientKey} reference={app.reference} initial={app.images?.['draft-' + item.clientKey]} onSaved={rememberImage} />)}
          </div>
        </>}
        {step === 7 && <ApplicationSummary app={app} values={draft} />}
      </section>
      <div className="club-actions">
        {step > 0 && <button className="button button--ghost" type="button" onClick={() => select(step - 1)}>Back</button>}
        {step < steps.length - 1 && <button className="button" type="button" onClick={() => select(step + 1)}>Continue</button>}
        <button className="button button--ghost" disabled={busy} type="button" onClick={() => void save()}>Save draft</button>
        {step === steps.length - 1 && <button className="button" disabled={busy} type="button" onClick={() => void save(true)}>Submit for review</button>}
      </div>
    </> : <>
      <ApplicationSummary app={app} values={draft} />
      {app.status === 'approved' && <div className="club-actions"><Link to={'/club-owner/' + app.venue} className="button">Manage club</Link>
        <Link to={'/clubs/' + app.venue} className="text-link">Public profile</Link></div>}
    </>}
    {notice && <p role="status">{notice}</p>}{error && <p role="alert" className="clubs-notice">{error}</p>}
    <History app={app} />
  </>;
}

function ApplicationRoute() {
  const { reference = '' } = useParams();
  const { result, retry } = useRequest(reference, detail);
  if (result.state === 'loading') return <p role="status">Loading application…</p>;
  if (result.state === 'error') return <RequestNotice message={result.message} retry={retry} />;
  return <ApplicationEditor key={reference} record={result.value} />;
}

export function ClubApplicationPage() {
  return <div className="wrap clubs-page"><Gate><ApplicationRoute /></Gate></div>;
}

function ReviewQueue() {
  const [offset, setOffset] = useState(0);
  const { result, retry } = useRequest('offset=' + offset, applicationsForReview);
  return <>
    <ClubHeading title="Club applications." eyebrow="Platform administration" />
    {result.state === 'loading' && <p role="status">Loading review queue…</p>}
    {result.state === 'error' && <RequestNotice message={result.message} retry={retry} />}
    {result.state === 'ready' && <>
      {result.value.applications.length === 0 && <p>There are no applications waiting for review.</p>}
      <div className="club-grid">{result.value.applications.map(app => <article className="club-card" key={app.reference}>
        <p className="club-status">{statusNames[app.status]}</p>
        <h2>{app.name}</h2><Link className="text-link" to={'/club-review/' + app.reference}>Review application</Link>
      </article>)}</div>
      <div className="club-actions">{offset > 0 && <button className="button button--ghost" onClick={() => setOffset(offset - 24)}>Previous page</button>}
        {result.value.next && <button className="button button--ghost" onClick={() => setOffset(offset + 24)}>Next page</button>}</div>
    </>}
  </>;
}

const reviewActions: Record<string, [string, string][]> = {
  submitted: [['review', 'Start review'], ['changes', 'Request changes'], ['approve', 'Approve club'], ['reject', 'Reject application']],
  review: [['changes', 'Request changes'], ['approve', 'Approve club'], ['reject', 'Reject application']],
  approved: [['suspend', 'Suspend club']],
  suspended: [['reinstate', 'Restore publication']],
};

function ReviewPanel({ record }: { record: Application }) {
  const { session, post } = useIdentity();
  const [app, setApp] = useState(record);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const actions = reviewActions[app.status] ?? [];
  async function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true); setError(''); setNotice('');
    try {
      await post('reauthenticate/', { password: values.get('password') });
      const updated = await clubRequest<Application>('club-review/' + app.reference + '/', { method: 'POST', csrf: session?.csrfToken,
        data: { action: values.get('action'), note: values.get('note'), version: app.version } });
      setApp(updated); form.reset(); setNotice('Review decision saved.');
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return <>
    <Link className="text-link" to="/club-review">Review queue</Link>
    <ClubHeading title={app.name} eyebrow="Platform club review">{statusNames[app.status]}</ClubHeading>
    <ApplicationSummary app={app} values={app.draft} />
    {actions.length > 0 && <form key={app.status} className="club-card club-section" onSubmit={review}>
      <h2>Record a decision</h2>
      <div className="club-fields">
        <label>Review action<select name="action">{actions.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
        <label>Reason<textarea name="note" maxLength={500} placeholder="Required for changes, rejection or suspension" /></label>
        <label>Confirm password<input name="password" type="password" autoComplete="current-password" required /></label>
      </div>
      <button className="button" disabled={busy}>Save review decision</button>
    </form>}
    {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
    <History app={app} />
  </>;
}

function ReviewRoute({ reference }: { reference: string }) {
  const { result, retry } = useRequest(reference, reviewDetail);
  if (result.state === 'loading') return <p role="status">Loading application…</p>;
  if (result.state === 'error') return <RequestNotice message={result.message} retry={retry} />;
  return <ReviewPanel key={reference} record={result.value} />;
}

export function ClubReview() {
  const { reference } = useParams();
  return <div className="wrap clubs-page"><Gate review>{reference ? <ReviewRoute reference={reference} /> : <ReviewQueue />}</Gate></div>;
}

function WorkspacePanel({ data, reload }: { data: Workspace; reload: () => void }) {
  const { session, post } = useIdentity();
  const club = data.club;
  const api = 'club-owner/workspaces/' + club.slug + '/';
  const [tab, setTab] = useState('overview');
  const reservationsHeading = useRef<HTMLHeadingElement>(null);
  const [profile, setProfile] = useState<Profile>(() => ({
    name: club.name, description: club.description, email: club.email, phone: club.phone, address: club.address,
    city: club.city, locality: club.locality, state: club.state, pin: club.pin, country: club.country,
    timeZone: club.timeZone, sports: club.sports.map(sport => sport.slug),
  }));
  const [facilityId, setFacilityId] = useState('');
  const [facility, setFacility] = useState<FacilityDraft>(blankFacility);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const operations = [
    ['Operational dashboard', '/account?role=admin&venue=' + club.slug],
    ['Financial and operational reports', '/staff/analytics?role=admin&venue=' + club.slug],
    ['Manage events', '/staff/events?venue=' + club.slug],
    ['Coaches and programmes', '/staff/coaching?venue=' + club.slug],
    ['Training calendar', '/staff/coaching/schedule?venue=' + club.slug],
    ['Equipment operations', '/staff/equipment?venue=' + club.slug],
    ['Membership orders', '/commerce?venue=' + club.slug],
  ];

  async function write(path: string, body: object, method: 'PATCH' | 'POST', success: string, password?: FormDataEntryValue | null) {
    setBusy(true); setError(''); setNotice('');
    try {
      if (password) await post('reauthenticate/', { password });
      const saved = await clubRequest<{ slug?: string }>(api + path, { method, csrf: session?.csrfToken, data: body });
      if (path === 'facilities/' && saved.slug) setFacilityId(saved.slug);
      setNotice(success);
      reload();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function chooseFacility(slug: string) {
    setFacilityId(slug);
    const match = data.facilities.find(item => item.slug === slug);
    if (!match) { setFacility({ ...blankFacility }); return; }
    const { slug: _slug, ...fields } = match;
    setFacility(fields);
  }

  return <>
    <ClubHeading title={club.name} eyebrow="Club workspace">{club.city}</ClubHeading>
    <div className="club-actions"><Link className="text-link" to="/club-owner">Your clubs</Link>
      <Link className="text-link" to={'/clubs/' + club.slug}>Preview public profile</Link>
      <Link className="text-link" to="/account">Athlete and staff account</Link></div>
    <div className="club-workspace">
    <nav className="club-steps club-workspace-nav" aria-label="Club workspace sections">
      {['overview', 'profile', 'facilities', 'staff', 'media', 'memberships'].map(key =>
        <button className="button button--ghost" aria-current={key === tab ? 'page' : undefined} key={key}
          onClick={() => setTab(key)}>{key[0].toUpperCase() + key.slice(1)}</button>)}
    </nav>
    <div className="club-workspace-content">
    {tab === 'overview' && <>
      <section className="club-card club-section">
        <h2 tabIndex={-1} ref={reservationsHeading}>Upcoming reservations</h2>
        {data.reservations.length === 0 ? <p>No upcoming reservations are recorded.</p> :
          <ul className="club-list club-reservation-list">{data.reservations.map(row => <li key={row.reference}>
            <strong>{row.facility}</strong> · {row.status} · <time dateTime={row.startsAt}>{new Date(row.startsAt).toLocaleString('en-IN', { timeZone: club.timeZone })}</time>
            {row.canCancel && <OwnerBookingCancellation api={api} row={row} onSaved={() => {
              setNotice('Reservation cancelled.'); reload(); reservationsHeading.current?.focus();
            }} />}
          </li>)}</ul>}
      </section>
      <div className="club-grid club-workspace-facts">
        <section className="club-card"><h2>Active facilities</h2><p>{data.facilities.filter(item => item.published).length}</p></section>
        <section className="club-card"><h2>Supported sports</h2><p>{club.sports.map(sport => sport.name).join(', ') || 'No sports listed.'}</p></section>
      </div>
      <nav className="club-card club-actions" aria-label="Venue operations">
        {operations.map(([label, href]) => <Link key={href} className="text-link" to={href}>{label}</Link>)}
      </nav>
    </>}
    {tab === 'profile' && <section className="club-card">
      <h2>Public club profile</h2>
      <ProfileFields values={profile} change={setProfile} fields={[...identityFields, ...locationFields]} />
      <SportsPicker value={profile.sports} change={sports => setProfile({ ...profile, sports })} />
      <p className="club-muted">Update affected facilities before removing a sport. Schedule and booking commitments are checked when you save.</p>
      <button className="button" disabled={busy} onClick={() => void write('', profile, 'PATCH', 'Club profile saved.')}>Save profile</button>
    </section>}
    {tab === 'facilities' && <>
      <section className="club-card">
        <h2>Facility inventory</h2>
        <label>Facility to manage<select value={facilityId} onChange={e => chooseFacility(e.target.value)}>
          <option value="">Add a facility</option>
          {data.facilities.map(item => <option key={item.slug} value={item.slug}>{item.name}</option>)}
        </select></label>
        <FacilityFields values={facility} change={setFacility} sports={club.sports.map(sport => sport.slug)} />
        <FacilityFields values={facility} change={setFacility} sports={club.sports.map(sport => sport.slug)} schedule />
        <p className="club-muted">Existing reservations and scheduled activities are checked before changes apply.</p>
        <button className="button" disabled={busy} onClick={() => void write('facilities/' + (facilityId ? facilityId + '/' : ''),
          facility, facilityId ? 'PATCH' : 'POST', 'Facility saved.')}>Save facility</button>
      </section>
      {facilityId && <>
        <form className="club-card club-section" onSubmit={event => {
          event.preventDefault();
          const values = new FormData(event.currentTarget);
          const kind = values.get('kind');
          const body = { date: values.get('date'), kind, ...(kind === 'special_hours' ? { opens: Number(values.get('opens')), closes: Number(values.get('closes')) } : {}) };
          void write('facilities/' + facilityId + '/closures/', body, 'POST', 'Schedule exception saved.');
        }}>
          <h2>Closures and maintenance</h2>
          <div className="club-fields">
            <label>Venue-local date<input type="date" name="date" required /></label>
            <label>Schedule exception<select name="kind"><option value="closure">All-day closure</option>
              <option value="maintenance">All-day maintenance</option><option value="special_hours">Special hours</option></select></label>
            <label>Special opening minute<input name="opens" type="number" min={0} max={1439} defaultValue={480} /></label>
            <label>Special closing minute<input name="closes" type="number" min={1} max={1440} defaultValue={1200} /></label>
          </div>
          <button className="button" disabled={busy}>Save schedule exception</button>
        </form>
        <ImageUpload csrf={session?.csrfToken ?? ''} label="Facility photo" slot={'facility-' + facilityId} reference={data.reference} />
      </>}
    </>}
    {tab === 'staff' && <section className="club-card">
      <h2>Club staff</h2>
      {data.staff.length ? <ul className="club-list">{data.staff.map(grant =>
        <li key={grant.email + grant.role}>{grant.email} · {grant.role}</li>)}</ul> : <p>No additional staff have access.</p>}
      <form onSubmit={event => {
        event.preventDefault();
        const values = new FormData(event.currentTarget);
        void write('staff/', { email: values.get('email'), role: values.get('role'), action: values.get('action') }, 'POST',
          'Staff access saved.', values.get('password'));
      }}>
        <div className="club-fields">
          <label>Verified staff email<input type="email" name="email" required /></label>
          <label>Staff role<select name="role"><option value="receptionist">Reception</option><option value="coach">Coach</option>
            <option value="sales_executive">Sales</option></select></label>
          <label>Access action<select name="action"><option value="grant">Grant access</option><option value="revoke">Revoke access</option></select></label>
          <label>Confirm your password<input type="password" name="password" autoComplete="current-password" required /></label>
        </div>
        <button className="button" disabled={busy}>Save staff access</button>
      </form>
    </section>}
    {tab === 'media' && <div className="club-grid">
      <ImageUpload csrf={session?.csrfToken ?? ''} label="Club logo" slot="logo" reference={data.reference} initial={club.images.logo} />
      <ImageUpload csrf={session?.csrfToken ?? ''} label="Club cover photo" slot="cover" reference={data.reference} initial={club.images.cover} />
    </div>}
    {tab === 'memberships' && <OwnerMemberships api={api} />}
    {notice && <p role="status">{notice}</p>}{error && <p role="alert" className="clubs-notice">{error}</p>}
    </div>
    </div>
  </>;
}

function WorkspaceRoute({ slug }: { slug: string }) {
  const { result, retry, reload, previous } = useRequest(slug, workspace);
  if (result.state === 'error' && !previous) return <RequestNotice message={result.message} retry={retry} />;
  const data = result.state === 'ready' ? result.value : previous;
  if (!data) return <p role="status">Loading club workspace…</p>;
  return <WorkspacePanel key={slug} data={data} reload={reload} />;
}

export function ClubWorkspace() {
  const { slug = '' } = useParams();
  return <div className="wrap clubs-page club-workspace-page"><Gate><WorkspaceRoute slug={slug} /></Gate></div>;
}
