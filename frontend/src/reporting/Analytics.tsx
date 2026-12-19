import { authenticatedFetch } from '../identity/authenticatedFetch';
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useSearchParams } from 'react-router-dom';
import { PublicRequestError, useRequest } from '../catalogue/useRequest';
import { ScheduleError } from '../coaching/Schedules';
import { Brand } from '../components/Brand';
import { useIdentity } from '../identity/Session';
import './reporting.css';

type Option = [string, string];
type Value = number | string;
type Unit = 'count' | 'inr_minor' | 'basis_points' | 'seconds';
type Datum = [string, Value];
type Series = { label: string; unit: Unit; points: Datum[] };
type Report = {
  report: string; title: string; role: string; roleLabel: string; venue: string; venueName: string; zone: string;
  from: string; to: string; previousFrom: string; previousTo: string; generatedAt: string;
  sport: string; category: string; status: string;
  roles: Option[]; reports: Option[]; venues: Option[]; sports: Option[]; categories: Option[]; statuses: Option[];
  metrics: { label: string; value: Value | null; previous: Value | null; unit: Unit; definition: string; basis: string }[];
  series: Series[]; tables: { label: string; unit: Unit; rows: Datum[] }[]; limitations: string[];
};

const api = '/api/v1/analytics/';
const whole = new Intl.NumberFormat('en-IN');
const fraction = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });
async function load(key: string, signal: AbortSignal): Promise<Report> {
  const response = await authenticatedFetch(api + '?' + key, { signal, cache: 'no-store' });
  const data = await response.json().catch(() => undefined);
  if (!response.ok || !data) throw new PublicRequestError(data?.message ?? 'Analytics is temporarily unavailable.');
  return data as Report;
}

function format(value: Value | null, unit: Unit) {
  if (value === null) return 'Unavailable';
  if (unit === 'inr_minor') {
    const minor = BigInt(value);
    const magnitude = minor < 0n ? -minor : minor;
    return (minor < 0n ? '−' : '') + '₹' + whole.format(magnitude / 100n) + '.' + String(magnitude % 100n).padStart(2, '0');
  }
  if (unit === 'basis_points') return fraction.format(Number(value) / 100) + '%';
  if (unit === 'seconds') return fraction.format(Number(value) / 3600) + ' h';
  return whole.format(Number(value));
}

function ReportTable({ title, rows, unit, dates = false }: { title: string; rows: Datum[]; unit: Unit; dates?: boolean }) {
  return <table className="report-table">
    <caption>{title}</caption>
    <thead><tr><th scope="col">{dates ? 'Calendar date' : 'Group'}</th><th scope="col">Value</th></tr></thead>
    <tbody>{rows.map(([label, value]) => <tr key={label}><th scope="row">{label}</th><td>{format(value, unit)}</td></tr>)}</tbody>
  </table>;
}

function Trend({ series, first, last }: { series: Series; first: string; last: string }) {
  if (!series.points.length) return <section className="coaching-card"><h3>{series.label}</h3><p>No recorded activity in this period.</p></section>;
  const start = Date.parse(first);
  const length = Math.round((Date.parse(last) - start) / 86400000) + 1;
  const values = new Map(series.points);
  const rows: Datum[] = Array.from({ length }, (_, index) => {
    const label = new Date(start + index * 86400000).toISOString().slice(0, 10);
    return [label, values.get(label) ?? 0];
  });
  const max = Math.max(1, ...rows.map(([, value]) => Number(value)));
  const coords = rows.map(([, value], index) => [length > 1 ? 8 + index * 884 / (length - 1) : 450, 142 - Number(value) / max * 126]);
  return <section className="coaching-card">
    <h3>{series.label}</h3>
    <div className="report-chart" aria-hidden="true">
      <span>{format(max, series.unit)}</span>
      <svg viewBox="0 0 900 150" preserveAspectRatio="none" focusable="false">
        <path d="M8 16H892 M8 79H892 M8 142H892" className="report-grid-lines" />
        <polyline points={coords.map(([x, y]) => x + ',' + y).join(' ')} className="report-trend-line" />
        {length === 1 && <circle cx={coords[0][0]} cy={coords[0][1]} r="5" className="report-data-point" />}
      </svg>
      <span>0</span>
      <div className="report-axis"><time>{first}</time><time>{last}</time></div>
    </div>
    <details><summary>Read daily values</summary><ReportTable title={series.label + ' by day'} rows={rows} unit={series.unit} dates /></details>
  </section>;
}

function Select({ name, title, options, value, changed, all }: { name: string; title: string; options: Option[]; value: string;
  changed?: (value: string) => void; all?: string }) {
  return <label>{title}<select name={name} value={changed ? value : undefined} defaultValue={changed ? undefined : value}
    onChange={changed ? (event) => changed(event.target.value) : undefined}>
    {all && <option value="">{all}</option>}
    {options.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
  </select></label>;
}

function Filters({ report, query, apply }: { report: Report; query: URLSearchParams; apply: (next: URLSearchParams) => void }) {
  const [period, setPeriod] = useState(query.get('period') ?? '30');
  function shift(name: string, value: string) {
    const next = new URLSearchParams(query);
    if (value) next.set(name, value); else next.delete(name);
    if (name === 'role') ['venue', 'report', 'sport', 'category', 'status'].forEach((field) => next.delete(field));
    if (name === 'report') ['sport', 'category', 'status'].forEach((field) => next.delete(field));
    apply(next);
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new URLSearchParams();
    for (const [key, value] of new FormData(event.currentTarget)) if (value) fields.set(key, String(value));
    apply(fields);
  }
  return <form className="coaching-filters report-controls" onSubmit={submit} aria-label="Reporting filters">
    <Select name="role" title="Analytics role" options={report.roles} value={report.role} changed={(v) => shift('role', v)} />
    <Select name="venue" title="Analytics venue" options={report.venues} value={report.venue}
      changed={(v) => shift('venue', v)} all={report.role === 'platform' ? 'All venues' : undefined} />
    <Select name="report" title="Report" options={report.reports} value={report.report} changed={(v) => shift('report', v)} />
    <Select name="period" title="Reporting period" options={[['7', 'Last 7 calendar days'], ['30', 'Last 30 calendar days'],
      ['90', 'Last 90 calendar days'], ['ytd', 'Year to date'], ['custom', 'Custom dates']]} value={period} changed={setPeriod} />
    {period === 'custom' && <>
      <label>From date<input name="from" type="date" defaultValue={query.get('from') ?? report.from} required /></label>
      <label>Through date<input name="to" type="date" defaultValue={query.get('to') ?? report.to} required /></label>
    </>}
    {report.sports.length > 0 && <Select name="sport" title="Sport" options={report.sports} value={report.sport} all="All sports" />}
    {report.categories.length > 0 && <Select name="category" title="Event category" options={report.categories} value={report.category} all="All categories" />}
    {report.statuses.length > 0 && <Select name="status" title="Lead status" options={report.statuses} value={report.status} all="All statuses" />}
    <button className="button">Apply reporting filters</button>
  </form>;
}

function AnalyticsContent({ query, apply }: { query: URLSearchParams; apply: (query: URLSearchParams) => void }) {
  const { result, previous, retry } = useRequest(query.toString(), load);
  const controls = result.state === 'ready' ? result.value : previous;
  const report = result.state === 'ready' ? result.value : undefined;
  return <>
    {controls && <Filters key={query.toString()} report={controls} query={query} apply={apply} />}
    {result.state === 'loading' && <p role="status">Loading analytics…</p>}
    {result.state === 'error' && <><ScheduleError message={result.message} retry={retry} />
      {query.size > 0 && <button className="button button--ghost" onClick={() => apply(new URLSearchParams())}>Reset report filters</button>}</>}
    {report && <article className="report-sheet">
      <div className="report-title">
        <div className="print-report-brand"><Brand variant="navigation" /></div>
        <div>
          <h2>{report.title}</h2>
          <p>{report.venueName} · {report.roleLabel} · {report.zone}</p>
          <p><time>{report.from}</time> through <time>{report.to}</time></p>
          <p>Generated <time dateTime={report.generatedAt}>{new Intl.DateTimeFormat('en-IN', {
            timeZone: report.zone, dateStyle: 'medium', timeStyle: 'short',
          }).format(new Date(report.generatedAt))}</time> · Demonstration operational data</p>
        </div>
        <div className="coaching-actions report-actions">
          <a className="button button--ghost" href={api + 'export/?' + query.toString()} download>Download CSV</a>
          <button className="button button--ghost" onClick={() => window.print()}>Print report</button>
        </div>
      </div>
      <p className="report-compare">Previous period · {report.previousFrom} through {report.previousTo}</p>
      <div className="report-metrics">{report.metrics.map((metric) => <section className="coaching-card" key={metric.label}>
        <h3>{metric.label}</h3><p className="report-value">{format(metric.value, metric.unit)}</p>
        {metric.basis === 'snapshot' ? <p className="coaching-badge">Current snapshot</p> :
          metric.previous !== null && <p>Previous period · {format(metric.previous, metric.unit)}</p>}
        <p>{metric.definition}</p>
      </section>)}</div>
      {report.series.length > 0 && <div className="report-trends">{report.series.map((series) =>
        <Trend key={series.label} series={series} first={report.from} last={report.to} />)}</div>}
      {report.tables.map((table) => <section className="coaching-card report-breakdown" key={table.label}>
        {table.rows.length ? <ReportTable title={table.label} rows={table.rows} unit={table.unit} /> :
          <><h3>{table.label}</h3><p>No records in this selection.</p></>}
      </section>)}
      <section className="coaching-card"><h3>Reporting notes</h3><ul>{report.limitations.map((note) => <li key={note}>{note}</li>)}</ul></section>
    </article>}
  </>;
}

export default function Analytics() {
  const [query, apply] = useSearchParams();
  const { session, loading, error, refresh } = useIdentity();
  const user = session?.user;
  if (!loading && !error && !user) return <Navigate replace to={'/login?next=' + encodeURIComponent('/staff/analytics' + (query.size ? '?' + query : ''))} />;
  if (user && !user.emailVerified) return <Navigate replace to="/verify-email" />;
  return <div className="wrap coaching-page analytics-page">
    <header className="report-header">
      <div><p className="eyebrow">Venue operations</p><h1>Business analytics</h1></div>
      <Link className="button button--ghost" to="/account">Operational dashboard</Link>
    </header>
    {loading ? <p role="status">Checking reporting access…</p> : error ? <ScheduleError message={error} retry={() => void refresh()} /> :
      user && <AnalyticsContent key={user.id} query={query} apply={apply} />}
  </div>;
}
