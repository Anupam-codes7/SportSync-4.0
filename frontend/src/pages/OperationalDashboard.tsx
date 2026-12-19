import { authenticatedFetch } from '../identity/authenticatedFetch';
import { Link, useSearchParams } from 'react-router-dom';
import { PublicRequestError, useRequest } from '../catalogue/useRequest';
import { ScheduleError } from '../coaching/Schedules';
import { Icon } from '../components/Icon';
import './operational-dashboard.css';

type Option = [string, string];
type Action = { title: string; path: string };
type Dashboard = {
  role: string; label: string; venue: string; venueName: string; roles: Option[]; venues: Option[];
  metrics: { label: string; value: number }[]; links: Action[];
  panels: { title: string; empty?: string; action?: Action;
    rows: (Action & { status: string; at: string | null; timeZone: string | null; detail: string })[] }[];
};

async function load(key: string, signal: AbortSignal): Promise<Dashboard> {
  const response = await authenticatedFetch('/api/v1/dashboard/?' + key, { signal, cache: 'no-store' });
  const body = await response.json().catch(() => undefined);
  if (!response.ok || !body) throw new PublicRequestError(body?.message ?? 'The dashboard is temporarily unavailable.');
  return body as Dashboard;
}

export default function OperationalDashboard({ owner }: { owner: number }) {
  const [params, setParams] = useSearchParams();
  const key = new URLSearchParams({ role: params.get('role') ?? '', venue: params.get('venue') ?? '',
    staff: params.get('staff') ?? '', view: String(owner) });
  const { result, retry, previous } = useRequest(key.toString(), load);
  const view = result.state === 'ready' ? result.value : previous;
  function select(field: 'role' | 'venue', choice: string) {
    const next = new URLSearchParams(params);
    next.delete('staff');
    if (choice) next.set(field, choice); else next.delete(field);
    if (field === 'role') next.delete('venue');
    setParams(next);
  }
  function reset() {
    const next = new URLSearchParams(params);
    next.delete('role');
    next.delete('venue');
    next.delete('staff');
    setParams(next);
  }
  return <section className="operational-dashboard" aria-label="Operational overview">
    <div className="account-card operational-heading">
      <div className="operational-heading-copy">
        <h2>{view?.label ?? 'Operational overview'}</h2>
        {view?.venueName && <p>{view.venueName}</p>}
      </div>
      <div className="operational-controls">
        {view && view.roles.length > 1 && <label>Dashboard role<select value={params.get('role') ?? view.role}
          onChange={(event) => select('role', event.target.value)}>
          {view.roles.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
        </select></label>}
        {view && view.venues.length > 0 && <label>Venue context<select value={params.get('venue') ?? view.venue}
          onChange={(event) => select('venue', event.target.value)}>
          {view.role === 'platform' && <option value="">All venues</option>}
          {view.venues.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
        </select></label>}
      </div>
    </div>
    {result.state === 'loading' ? <div className="account-card operational-loading"><p role="status">Loading operational overview…</p></div> : result.state === 'error' ?
      <><ScheduleError message={result.message} retry={retry} />
        {(params.has('role') || params.has('venue')) && <button className="button button--ghost" onClick={reset}>Reset dashboard selection</button>}</>
      : <>
        <div className="operational-body">
        <div className="operational-panels">{result.value.panels.map((panel) => <section className="account-card" key={panel.title}>
          <h3>{panel.title}</h3>
          {panel.rows.length === 0 ? <p>{panel.empty ?? 'No records to show.'}</p> : <ul>{panel.rows.map((row, index) => <li key={index}>
            <Link to={row.path}>{row.title}</Link><span className="account-status">{row.status}</span>
            {row.at && <time dateTime={row.at}>{new Intl.DateTimeFormat('en-IN', {
              dateStyle: 'medium', timeStyle: 'short', timeZone: row.timeZone ?? undefined,
            }).format(new Date(row.at))}{row.timeZone ? ' · ' + row.timeZone : ''}</time>}
            {row.detail && <span>{row.detail}</span>}
          </li>)}</ul>}
          {panel.action && <Link className="button button--ghost" to={panel.action.path}>{panel.action.title}</Link>}
        </section>)}</div>
        {result.value.links.length > 0 && <nav className="account-card operational-links" aria-label="Operational quick actions">
          <h3>Quick actions</h3>
          <ul>{result.value.links.map((action) => <li key={action.path}><Link to={action.path}>
            <span>{action.title}</span><Icon name="diagonal" size={15} />
          </Link></li>)}</ul>
        </nav>}
        </div>
        {result.value.metrics.length > 0 && <dl className="operational-metrics">{result.value.metrics.map(({ label, value }) => <div key={label} className="account-card">
          <dt>{label}</dt><dd>{value}</dd>
        </div>)}</dl>}
      </>}
  </section>;
}
