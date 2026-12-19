import { lazy, Suspense, useState, type ReactNode } from 'react';
import { Link, Navigate, NavLink, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useIdentity } from '../identity/Session';
import { useRequest } from '../catalogue/useRequest';
import {
  canManageCoaching, isCoach, levels, readCoaching, statuses, type StaffCoach,
  type StaffCoachDetail, type StaffOptions, type StaffProgramme,
} from './api';
import { CoachingFilters, CoachingHero, CoachingState } from './Public';
import { CoachEditor, ProgrammeEditor, SelfEditor } from './StaffForms';
import { OwnSchedule } from './Schedules';

const ScheduleWorkspace = lazy(() => import('./ScheduleWorkspace'));

const base = '/staff/coaching';
const coachHome = '/account/coaching';
const optionsRequest = (_: string, signal: AbortSignal) => readCoaching<StaffOptions>('staff/options/', signal);
const coachList = (key: string, signal: AbortSignal) => readCoaching<{ results: StaffCoach[] }>('staff/coaches/' + key, signal);
const programmeList = (key: string, signal: AbortSignal) => readCoaching<{ results: StaffProgramme[] }>('staff/programmes/' + key, signal);
const detailRequest = (key: string, signal: AbortSignal) => readCoaching<StaffCoachDetail>(key, signal);
const programmeRequest = (key: string, signal: AbortSignal) => readCoaching<{ programme: StaffProgramme }>(key, signal);

function Table({ title, headings, rows }: { title: string; headings: string[]; rows: { key: string; cells: ReactNode[] }[] }) {
  if (!rows.length) return <p className="coaching-message" role="status">No {title.toLowerCase()} found.</p>;
  return <div className="coaching-table-frame" tabIndex={0} role="region" aria-label={title}>
    <table className="coaching-table"><caption>{title}</caption>
      <thead><tr>{headings.map((heading) => <th key={heading} scope="col">{heading}</th>)}</tr></thead>
      <tbody>{rows.map((row) => <tr key={row.key}>{row.cells.map((cell, index) => index === 0
        ? <th key={index} scope="row">{cell}</th> : <td key={index}>{cell}</td>)}</tr>)}</tbody>
    </table>
  </div>;
}

function CoachTable({ rows }: { rows: StaffCoach[] }) {
  return <Table title="Coaches" headings={['Coach', 'Primary sport', 'Venues', 'Status']} rows={rows.map((coach) => ({
    key: coach.reference, cells: [<Link className="coaching-link" to={base + '/coaches/' + coach.reference}>{coach.displayName}</Link>,
      coach.primarySport.name, coach.venues.map((item) => item.name).join(', '), statuses[coach.status]],
  }))} />;
}

function ProgrammeTable({ rows, staff = false, assignments = false }: { rows: StaffProgramme[]; staff?: boolean; assignments?: boolean }) {
  return <Table title={assignments ? 'Programme assignments' : 'Training programmes'} headings={['Programme', 'Sport', 'Venue', 'Status']}
    rows={rows.map((programme) => ({
      key: programme.reference,
      cells: [staff ? <Link className="coaching-link" to={base + '/programmes/' + programme.reference}>{programme.name}</Link> : programme.name,
        programme.sport.name, programme.venue.name, statuses[programme.status]],
    }))} />;
}

function StaffList({ programmes }: { programmes: boolean }) {
  const [query] = useSearchParams();
  const search = query.size ? '?' + query.toString() : '';
  const options = useRequest('', optionsRequest);
  const venues = options.result.state === 'ready' ? options.result.value.venues : [];
  return <>
    <Link className="button" to={base + (programmes ? '/programmes/new' : '/coaches/new')}>{programmes ? 'New programme' : 'New coach profile'}</Link>
    <CoachingFilters placeholder={programmes ? 'Programme name' : 'Coach name'} fields={[
      { name: 'venue', label: 'Venue', options: venues.map((item) => [item.slug, item.name]) },
      { name: 'status', label: 'Publication', options: Object.entries(statuses) },
    ]} />
    {options.result.state === 'error' && <CoachingState result={options.result} retry={options.retry} />}
    {programmes ? <ProgrammeList search={search} /> : <CoachList search={search} />}
  </>;
}

function CoachList({ search }: { search: string }) {
  const { result, retry } = useRequest(search, coachList);
  return result.state === 'ready' ? <CoachTable rows={result.value.results} /> : <CoachingState result={result} retry={retry} />;
}

function ProgrammeList({ search }: { search: string }) {
  const { result, retry } = useRequest(search, programmeList);
  return result.state === 'ready' ? <ProgrammeTable rows={result.value.results} staff /> : <CoachingState result={result} retry={retry} />;
}

function CoachSummary({ coach }: { coach: StaffCoach }) {
  return <section className="coaching-section"><h2>{coach.displayName}</h2>
    <p className="coaching-meta">{coach.primarySport.name} · {coach.experienceYears} years coaching · {statuses[coach.status]}</p>
    {coach.isSynthetic && <p className="coaching-notice">Synthetic coach profile.</p>}
    <dl className="coaching-record-meta">
      <div><dt>Assigned venues</dt><dd>{coach.venues.map((item) => item.name).join(', ') || 'None'}</dd></div>
      <div><dt>Additional sports</dt><dd>{coach.specializations.map((item) => item.name).join(', ') || 'None'}</dd></div>
      <div><dt>Qualifications</dt><dd>{coach.qualifications.map(({ title, issuer }) => [title, issuer].filter(Boolean).join(' · ')).join(', ') || 'None recorded'}</dd></div>
    </dl>
    {coach.status === 'archived' && <dl className="coaching-record-meta">
      <div><dt>Biography</dt><dd>{coach.biography}</dd></div>
      <div><dt>Focus</dt><dd>{coach.focus}</dd></div><div><dt>Philosophy</dt><dd>{coach.philosophy}</dd></div>
    </dl>}
  </section>;
}

function CoachRecord({ reference, creating, self, csrf }: { reference?: string; creating: boolean; self: boolean; csrf: string }) {
  const navigate = useNavigate();
  const [revision, setRevision] = useState(0);
  const [message, setMessage] = useState('');
  const path = self ? 'me/' : 'staff/coaches/' + (reference ? reference + '/' : '');
  const detail = useRequest(creating ? '' : path + '?rev=' + revision, detailRequestWhenNeeded);
  const options = useRequest(self ? 'skip' : String(revision), coachOptionsWhenNeeded);
  const saved = (result: { reference: string; inScope?: boolean }, success: string) => {
    setMessage(success);
    if (result.inScope === false) navigate(base + '/coaches', { state: { message: success } });
    else if (creating) navigate(base + '/coaches/' + result.reference, { state: { message: success }, replace: true });
    else setRevision((value) => value + 1);
  };
  const workflow = { path, csrf, creating, saved };
  const state = useLocation().state as { message?: string } | null;
  const feedback = message || state?.message;
  const coach = detail.result.state === 'ready' ? detail.result.value?.coach : undefined;
  return <>
    {!self && <Link className="coaching-link" to={base + '/coaches'}>All coach profiles</Link>}
    {feedback && <p className="coaching-form-feedback" role="status">{feedback}</p>}
    {!creating && detail.result.state !== 'ready' ? <CoachingState result={detail.result} retry={detail.retry} /> : <>
      {coach && <CoachSummary coach={coach} />}
      {self && coach && <SelfEditor key={revision} coach={coach} workflow={workflow} />}
      {!self && (options.result.state === 'ready' && options.result.value
        ? <CoachEditor key={revision} coach={coach} options={options.result.value} workflow={workflow} />
        : options.result.state !== 'ready' && <CoachingState result={options.result} retry={options.retry} />)}
      {detail.result.state === 'ready' && detail.result.value &&
        <ProgrammeTable rows={detail.result.value.programmes} staff={!self} assignments />}
    </>}
  </>;
}

const detailRequestWhenNeeded = (key: string, signal: AbortSignal) => key ? detailRequest(key, signal) : Promise.resolve(null);
const coachOptionsWhenNeeded = (key: string, signal: AbortSignal) => key === 'skip' ? Promise.resolve(null) : optionsRequest(key, signal);
const programmeWhenNeeded = (key: string, signal: AbortSignal) => key ? programmeRequest(key, signal) : Promise.resolve(null);

function ProgrammeRecord({ reference, creating, csrf }: { reference?: string; creating: boolean; csrf: string }) {
  const navigate = useNavigate();
  const [revision, setRevision] = useState(0);
  const [message, setMessage] = useState('');
  const path = 'staff/programmes/' + (reference ? reference + '/' : '');
  const detail = useRequest(creating ? '' : path + '?rev=' + revision, programmeWhenNeeded);
  const options = useRequest(String(revision), optionsRequest);
  const coaches = useRequest('', coachList);
  const state = useLocation().state as { message?: string } | null;
  const feedback = message || state?.message;
  const problem = [detail, options, coaches].find((item) => item.result.state === 'error')
    ?? [detail, options, coaches].find((item) => item.result.state === 'loading');
  const programme = detail.result.state === 'ready' ? detail.result.value?.programme : undefined;
  return <>
    <Link className="coaching-link" to={base + '/programmes'}>All training programmes</Link>
    {feedback && <p className="coaching-form-feedback" role="status">{feedback}</p>}
    {problem && problem.result.state !== 'ready' && <CoachingState result={problem.result} retry={problem.retry} />}
    {programme && <section className="coaching-section"><h2>{programme.name}</h2>
      <p className="coaching-meta">{programme.sport.name} · {programme.venue.name} · {levels[programme.level]} · {statuses[programme.status]}</p>
      {programme.status === 'archived' && <dl className="coaching-record-meta">
        <div><dt>Description</dt><dd>{programme.description}</dd></div><div><dt>Objectives</dt><dd>{programme.objectives}</dd></div>
        <div><dt>Audience</dt><dd>{programme.audience}</dd></div>
        <div><dt>Duration</dt><dd>{programme.durationMinutes ? programme.durationMinutes + ' minutes' : 'Unspecified'}</dd></div>
        <div><dt>Coaches</dt><dd>{programme.coaches.map((coach) => coach.displayName).join(', ') || 'None'}</dd></div>
        <div><dt>Facilities</dt><dd>{programme.facilities.map((item) => item.name).join(', ') || 'None'}</dd></div>
      </dl>}
    </section>}
    {(creating || programme) && options.result.state === 'ready' && coaches.result.state === 'ready' &&
      <ProgrammeEditor key={revision} programme={programme} coaches={coaches.result.value.results} options={options.result.value}
        workflow={{ path, csrf, creating, saved: (result, success) => {
          setMessage(success);
          if (creating) navigate(base + '/programmes/' + result.reference, { state: { message: success }, replace: true });
          else setRevision((value) => value + 1);
        } }} />}
  </>;
}

export default function Workspace() {
  const { session, loading, error, refresh } = useIdentity();
  const { pathname } = useLocation();
  const { reference } = useParams();
  const self = pathname === coachHome;
  const schedules = pathname === base + '/schedule';
  const programmes = pathname.startsWith(base + '/programmes');
  const creating = reference === 'new';
  const user = session?.user;
  if (!user && !loading && !error) return <Navigate replace to={'/login?next=' + encodeURIComponent(pathname)} />;
  if (user && !user.emailVerified) return <Navigate replace to="/verify-email" />;
  if (user && pathname === base) return <Navigate replace to={base + '/coaches'} />;
  return <div className="wrap coaching-page">
    <CoachingHero label="SportSync operations" title={self ? 'My coaching profile' : schedules ? 'Training schedule' : 'Coaching workspace'} />
    {loading ? <p className="coaching-message" role="status">Checking account access…</p>
      : error ? <div className="coaching-message"><p role="alert">{error}</p>
        <button className="button" onClick={() => void refresh()}>Try again</button></div>
      : user && (self ? isCoach(user) : canManageCoaching(user)) ? <>
        <nav className="coaching-workspace-nav" aria-label="Coaching workspace">
          <Link className="coaching-link" to="/account">Account</Link>
          {canManageCoaching(user) && <>
            <NavLink className="coaching-link" to={base + '/coaches'}>Coach profiles</NavLink>
            <NavLink className="coaching-link" to={base + '/programmes'}>Training programmes</NavLink>
            <NavLink className="coaching-link" to={base + '/schedule'}>Schedule</NavLink>
            <NavLink className="coaching-link" to={base + '/attendance'}>Attendance review</NavLink>
          </>}
          {isCoach(user) && <NavLink className="coaching-link" to={coachHome}>My coaching profile</NavLink>}
          {isCoach(user) && <NavLink className="coaching-link" to={coachHome + '/attendance'}>My attendance rosters</NavLink>}
        </nav>
        {schedules ? <Suspense fallback={<p role="status">Loading the calendar…</p>}><ScheduleWorkspace csrf={session.csrfToken} /></Suspense> : self || reference ? programmes
          ? <ProgrammeRecord key={pathname} reference={creating ? undefined : reference} creating={creating} csrf={session.csrfToken} />
          : <CoachRecord key={pathname} reference={creating ? undefined : reference} creating={creating} self={self} csrf={session.csrfToken} />
          : <StaffList key={pathname} programmes={programmes} />}
        {self && <OwnSchedule />}
      </> : <p className="coaching-message" role="alert">You do not have access to this coaching workspace.</p>}
  </div>;
}
