import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { useIdentity } from '../identity/Session';
import { CoachingHero } from '../coaching/Public';
import { EquipmentState, RentalCard } from './Equipment';
import { conditions, read, rentalStatuses, search, useEquipmentWrite, type Inventory, type Item, type Option, type Rental, type Stock, type Venue } from './api';

type Asset = { code: string; condition: string; status: string };
type Detail = Inventory & { admin: boolean; assets: Asset[];
  maintenance: { reference: string; status: string; quantity: number; assetCode: string | null; reason: string }[];
  audit: { kind: string; before: string; after: string; reason: string; quantityDelta: number; actor: string; at: string;
    rental: string | null; assetCode: string | null }[] };
type Workspace = { coach: false; results: Inventory[]; venues: Venue[]; adminVenues: Venue[]; rentals: Rental[]; sports: Option[] }
  | { coach: true; results: (Stock & { item: Item })[] };
const board = (key: string, signal: AbortSignal) => read<Workspace>(key, signal);
const inventory = (key: string, signal: AbortSignal) => key ? read<Detail>(key, signal) : Promise.resolve(null);
const string = (data: FormData, name: string) => String(data.get(name) ?? '');
const integer = (data: FormData, name: string) => Number(data.get(name));
const words = (value: string) => value.replaceAll('_', ' ');

function Condition({ name = 'condition', label = 'Inspection condition', damaged = true }: { name?: string; label?: string; damaged?: boolean }) {
  return <label>{label}<select name={name} defaultValue="good">{conditions.filter((value) => damaged || value !== 'damaged')
    .map((value) => <option key={value}>{value}</option>)}</select></label>;
}

function CatalogueForm({ workspace, item, csrf, changed }: { workspace: Extract<Workspace, { coach: false }>; item?: Item;
  csrf: string; changed: (message: string) => void }) {
  const write = useEquipmentWrite(csrf);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const lines = (key: string) => string(data, key).split('\n').map((row) => row.trim()).filter(Boolean).map((row) => row.split('|').map((part) => part.trim()));
    const body = {
      name: string(data, 'name'), category: string(data, 'category'), description: string(data, 'description'),
      status: string(data, 'status'), brandModel: string(data, 'brandModel'), image: string(data, 'image'), imageAlt: string(data, 'imageAlt'),
      sports: data.getAll('sports'), specifications: lines('specifications').map(([label, value]) => ({ label, value: value ?? '' })),
      hotspots: lines('hotspots').map(([label, detail, angle]) => ({ label, detail: detail ?? '', angle: Number(angle) })),
      ...(!item && { slug: string(data, 'slug'), venue: string(data, 'venue'), trackingMode: string(data, 'trackingMode') }),
    };
    void write.run(item ? 'staff/items/' + item.reference + '/' : 'staff/items/', body, item ? 'PATCH' : 'POST')
      .then((result) => { if (result) changed(item ? 'Catalogue entry updated.' : 'Catalogue entry and venue stock created.'); });
  }
  return <details className="training-panel"><summary>{item ? 'Edit catalogue entry' : 'New catalogue entry'}</summary>
    <form className="coaching-editor" onSubmit={submit}>
      {write.error && <p role="alert">{write.error}</p>}
      <div className="coaching-form-grid">
        <label>Equipment name<input name="name" required maxLength={120} defaultValue={item?.name} /></label>
        <label>Category<input name="category" required maxLength={60} defaultValue={item?.category} /></label>
        <label>Brand or model<input name="brandModel" maxLength={120} defaultValue={item?.brandModel} /></label>
        <label>Publication status<select name="status" defaultValue={item?.status ?? 'draft'}>
          {['draft', 'published', 'archived'].map((value) => <option key={value}>{value}</option>)}</select></label>
        {!item && <>
          <label>Catalogue slug<input name="slug" required maxLength={50} pattern="[a-z0-9]+(-[a-z0-9]+)*" /></label>
          <label>Tracking<select name="trackingMode"><option value="individual">Individual assets</option><option value="bulk">Bulk quantity</option></select></label>
          <label>Stock venue<select name="venue">{workspace.adminVenues.map((venue) => <option key={venue.slug} value={venue.slug}>{venue.name}</option>)}</select></label>
        </>}
        <label>Bundled image path<input name="image" maxLength={240} defaultValue={item?.image} /></label>
        <label>Image description<input name="imageAlt" maxLength={220} defaultValue={item?.imageAlt} /></label>
      </div>
      <label>Description<textarea name="description" maxLength={2000} defaultValue={item?.description} /></label>
      <fieldset><legend>Sports</legend><div className="coaching-choices">{workspace.sports.map((sport) =>
        <label key={sport.slug}><input type="checkbox" name="sports" value={sport.slug}
          defaultChecked={item?.sports.some((choice) => choice.slug === sport.slug)} />{sport.name}</label>)}</div></fieldset>
      <label>Specifications, one label | value per line<textarea name="specifications" defaultValue={item?.specifications.map((part) => part.label + ' | ' + part.value).join('\n')} /></label>
      <label>Hotspots, one label | detail | angle per line<textarea name="hotspots" defaultValue={item?.hotspots.map((part) => part.label + ' | ' + part.detail + ' | ' + part.angle).join('\n')} /></label>
      <div><button className="button" disabled={write.busy}>{item ? 'Save catalogue entry' : 'Create catalogue entry'}</button></div>
    </form>
  </details>;
}

function StockActions({ stock, csrf, changed }: { stock: Detail; csrf: string; changed: (message: string) => void }) {
  const [action, choose] = useState('maintenance');
  const write = useEquipmentWrite(csrf);
  const identity = useIdentity();
  const [verifying, setVerifying] = useState(false);
  const path = 'staff/stocks/' + stock.reference + '/';
  const bulk = stock.item.trackingMode === 'bulk';
  const fresh = ['adjust', 'register', 'retire'].includes(action);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    if (fresh) {
      setVerifying(true);
      try { await identity.post('reauthenticate/', { password: data.get('password') }); }
      catch (error) { write.setError(error instanceof Error ? error.message : 'Password confirmation failed.'); return; }
      finally { (form.elements.namedItem('password') as HTMLInputElement).value = ''; setVerifying(false); }
    }
    const body = {
      reason: string(data, 'reason'), notes: string(data, 'notes'),
      ...(data.has('quantity') && { quantity: integer(data, 'quantity') }),
      ...(data.has('asset') && { assetCode: string(data, 'asset') }),
      ...(data.has('condition') && { condition: string(data, 'condition') }),
      ...(action === 'maintenance' && bulk && { fromDamaged: data.has('fromDamaged') }),
    };
    const result = await write.run<{ warnings?: string[] }>(action === 'clear' ? path + 'maintenance/' + string(data, 'case') + '/clear/' : path + action + '/',
      action === 'clear' ? { condition: body.condition, notes: body.notes } : body);
    if (result) { form.reset(); changed(result.warnings?.join(' ') || 'Inventory operation recorded.'); }
  }
  return <section className="training-panel"><h2>Inventory operations</h2>
    <form className="training-form" onSubmit={(event) => void submit(event)}>
      <label>Inventory action<select value={action} onChange={(event) => choose(event.target.value)}>
        <option value="maintenance">Open maintenance hold</option>
        {stock.admin && <>
          <option value="clear">Clear maintenance</option>
          {bulk ? <option value="adjust">Adjust bulk quantity</option> : <><option value="register">Register asset</option><option value="retire">Retire asset</option></>}
        </>}
      </select></label>
      {action === 'clear' ? <>
        <label>Open hold<select name="case" required defaultValue=""><option value="">Choose a hold</option>
          {stock.maintenance.filter((row) => row.status === 'open').map((row) => <option value={row.reference} key={row.reference}>{row.assetCode || row.quantity + ' units'} · {row.reason}</option>)}
        </select></label><Condition damaged={false} /><label>Clearance notes<input name="notes" required maxLength={400} /></label>
      </> : <>
        {action !== 'register' && <label>Reason<input name="reason" required maxLength={400} /></label>}
        {bulk ? <label>{action === 'adjust' ? 'New total quantity' : 'Quantity held'}<input name="quantity" type="number" min={action === 'adjust' ? 0 : 1} max={65535} required /></label>
          : action === 'register' ? <label>Asset code<input name="asset" required maxLength={48} /></label>
            : <label>Asset code<select name="asset" required defaultValue=""><option value="">Choose an asset</option>
              {stock.assets.filter((asset) => ['available', 'damaged'].includes(asset.status)).map((asset) => <option key={asset.code}>{asset.code}</option>)}
            </select></label>}
        {(action === 'maintenance' || action === 'register') && <Condition damaged={action === 'maintenance'} />}
        {action === 'maintenance' && bulk && <label className="equipment-inline">
          <input type="checkbox" name="fromDamaged" />Transfer units already recorded as damaged
        </label>}
      </>}
      {fresh && <label>Confirm your password<input type="password" name="password" autoComplete="current-password" required /></label>}
      {write.error && <p role="alert">{write.error}</p>}
      <div><button className="button" disabled={write.busy || verifying}>Record operation</button></div>
    </form>
  </section>;
}

function AddVenue({ stock, venues, csrf, changed }: { stock: Detail; venues: Venue[]; csrf: string; changed: (message: string) => void }) {
  const write = useEquipmentWrite(csrf);
  const others = venues.filter((venue) => venue.slug !== stock.venue.slug);
  if (!others.length) return null;
  return <details><summary>Add a venue stock pool</summary><form className="training-form" onSubmit={(event) => {
    event.preventDefault();
    const venue = string(new FormData(event.currentTarget), 'venue');
    void write.run('staff/items/' + stock.item.reference + '/stocks/', { venue }).then((result) => {
      if (result) changed('Venue stock pool ready.');
    });
  }}><label>Additional venue<select name="venue">{others.map((venue) => <option value={venue.slug} key={venue.slug}>{venue.name}</option>)}</select></label>
    {write.error && <p role="alert">{write.error}</p>}<div><button className="button" disabled={write.busy}>Add venue stock</button></div>
  </form></details>;
}

function RentalActions({ rental, stock, csrf, changed }: { rental: Rental; stock?: Detail; csrf: string; changed: (message: string) => void }) {
  const [action, choose] = useState(rental.status === 'issued' ? 'return' : 'issue');
  const write = useEquipmentWrite(csrf);
  const bulk = rental.trackingMode === 'bulk';
  const assets = rental.assets?.filter((asset) => !asset.returned) ?? [];
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const selected = data.getAll('assets').map(String);
    const body = action === 'cancel' ? { reason: string(data, 'reason') }
      : action === 'issue' ? { assetCodes: selected } : {
        expectedReturned: rental.returnedQuantity, notes: string(data, 'notes'),
        ...(bulk ? { quantity: integer(data, 'quantity'), damagedQuantity: integer(data, 'damaged'), condition: string(data, 'condition') }
          : { assetReturns: selected.map((code) => ({ assetCode: code, condition: string(data, code) })) }),
      };
    void write.run('staff/rentals/' + rental.reference + '/' + action + '/', body).then((result) => {
      if (result) changed(action === 'issue' ? 'Equipment issued.' : action === 'return' ? 'Physical return recorded.' : 'Reservation cancelled.');
    });
  }
  if (!['reserved', 'issued'].includes(rental.status)) return null;
  return <details><summary>Loan operations</summary>
    <form className="coaching-editor" onSubmit={submit}>
      <label>Action<select value={action} onChange={(event) => choose(event.target.value)}>
        {rental.status === 'issued' ? <option value="return">Return equipment</option>
          : <><option value="issue">Issue equipment</option><option value="cancel">Cancel reservation</option></>}
      </select></label>
      {action === 'cancel' && <label>Cancellation reason<input name="reason" maxLength={200} required /></label>}
      {action === 'issue' && !bulk && <fieldset><legend>Available assets</legend>
        {!stock && <p>Load this item’s venue stock to select physical assets.</p>}
        {stock?.assets.filter((asset) => asset.status === 'available').map((asset) => <label className="equipment-inline" key={asset.code}>
          <input type="checkbox" name="assets" value={asset.code} />{asset.code} · {asset.condition}</label>)}
      </fieldset>}
      {action === 'return' && <>
        {bulk ? <>
          <label>Units returned now<input name="quantity" type="number" min={1} max={rental.outstandingQuantity} required /></label>
          <label>Damaged units in this return<input name="damaged" type="number" min={0} max={rental.outstandingQuantity} defaultValue={0} required /></label>
          <Condition damaged={false} />
        </> : <fieldset><legend>Returned assets</legend>{assets.map((asset) => <div key={asset.code}>
          <label className="equipment-inline"><input type="checkbox" name="assets" value={asset.code} />{asset.code}</label>
          <Condition name={asset.code} label={'Condition for ' + asset.code} />
        </div>)}</fieldset>}
        <label>Inspection notes<input name="notes" maxLength={400} /></label>
      </>}
      {write.error && <p role="alert">{write.error}</p>}
      <div><button className="button" disabled={write.busy || action === 'issue' && !bulk && !stock}>
        {action === 'issue' ? 'Confirm physical issue' : action === 'return' ? 'Confirm physical return' : 'Confirm cancellation'}
      </button></div>
    </form>
  </details>;
}

export default function StaffEquipment({ csrf }: { csrf: string }) {
  const [filters, setFilters] = useState({ q: '', venue: '', status: '' });
  const [revision, refresh] = useState(0);
  const [selected, select] = useState('');
  const [message, announce] = useState('');
  const request = useRequest(search('staff/', { ...filters, revision: String(revision) }), board);
  const detail = useRequest(selected ? 'staff/stocks/' + selected + '/?revision=' + revision : '', inventory);
  const data = request.result.state === 'ready' ? request.result.value : request.previous;
  const stock = detail.result.state === 'ready' ? detail.result.value : detail.previous;
  const changed = (text: string) => { announce(text); refresh((value) => value + 1); };
  return <>
    <CoachingHero label="Venue operations" title="Equipment workspace" />
    <Link className="coaching-link" to="/account">Account</Link>
    {message && <p className="coaching-form-feedback" role="status">{message}</p>}
    {request.result.state !== 'ready' && <EquipmentState result={request.result} retry={request.retry} />}
    {data?.coach && <section className="coaching-section"><h2>Equipment for assigned sports</h2>
      {data.results.length ? data.results.map((row) => <p key={row.reference}>{row.item.name} · {row.venue.name} · {row.availableQuantity} available</p>)
        : <p>No equipment is associated with upcoming assigned sessions.</p>}
    </section>}
    {data && !data.coach && <>
      <form className="coaching-filters" role="search" aria-label="Inventory filters" onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        setFilters({ q: string(form, 'q'), venue: string(form, 'venue'), status: string(form, 'status') });
      }}>
        <label>Search inventory<input type="search" name="q" /></label>
        <label>Venue<select name="venue"><option value="">All venues</option>
          {data.venues.map((venue) => <option key={venue.slug} value={venue.slug}>{venue.name}</option>)}</select></label>
        <label>Loan status<select name="status"><option value="">All statuses</option>
          {rentalStatuses.map((status) => <option key={status}>{status}</option>)}</select></label>
        <button className="button">Apply filters</button>
      </form>
      {data.adminVenues.length > 0 && <CatalogueForm workspace={data} csrf={csrf} changed={changed} />}
      <section className="coaching-section"><h2>Venue inventory</h2>
        <div className="coaching-table-frame" role="region" aria-label="Venue inventory table" tabIndex={0}>
          <table className="coaching-table"><caption>Equipment stock pools</caption>
            <thead><tr>{['Equipment', 'Venue', 'Tracking', 'Physical free', 'Reserved', 'Issued', 'Maintenance', 'Damaged'].map((header) =>
              <th key={header} scope="col">{header}</th>)}</tr></thead>
            <tbody>{data.results.map((row) => <tr key={row.reference}>
              <th scope="row"><button className="button button--ghost" onClick={() => select(row.reference)}>{row.item.name}</button></th>
              <td>{row.venue.name}</td><td>{row.item.trackingMode}</td>
              {['availableNow', 'reservedQuantity', 'issuedQuantity', 'maintenanceQuantity', 'damagedQuantity'].map((key) =>
                <td key={key}>{row.metrics[key]}</td>)}
            </tr>)}</tbody>
          </table>
        </div>
      </section>
      {selected && detail.result.state !== 'ready' && <EquipmentState result={detail.result} retry={detail.retry} />}
      {stock?.reference === selected && <section className="coaching-section"><h2>{stock.item.name} · {stock.venue.name}</h2>
        <StockActions key={selected} stock={stock} csrf={csrf} changed={changed} />
        {stock.admin && stock.item.status !== 'archived' && <CatalogueForm key={stock.item.reference} workspace={data} item={stock.item} csrf={csrf} changed={changed} />}
        {stock.admin && stock.item.status !== 'archived' && <AddVenue stock={stock} venues={data.adminVenues} csrf={csrf} changed={changed} />}
        {stock.assets.length > 0 && <details><summary>Asset inventory</summary><ul>
          {stock.assets.map((row) => <li key={row.code}>{row.code} · {row.condition} · {row.status}</li>)}</ul></details>}
        <details><summary>Maintenance history</summary><ul>{stock.maintenance.map((row) => <li key={row.reference}>
          {row.assetCode || row.quantity + ' units'} · {row.status} · {row.reason}</li>)}</ul></details>
        {stock.admin && <details><summary>Scoped audit history</summary><ul>{stock.audit.map((row, index) => <li key={row.at + index}>
          <strong>{words(row.kind)}</strong> · {row.actor} · <time dateTime={row.at}>{row.at.slice(0, 16).replace('T', ' ')} UTC</time>
          {row.assetCode && <span> · {row.assetCode}</span>}{row.rental && <span> · {row.rental}</span>}
          <p>{row.before} {row.after && '→ ' + row.after} · Change {row.quantityDelta} · {row.reason}</p>
        </li>)}</ul></details>}
      </section>}
      <section className="coaching-section"><h2>Reservation and loan queue</h2>
        {data.rentals.length ? <div className="schedule-cards">{data.rentals.map((rental) => <RentalCard key={rental.reference} rental={rental}>
          {selected !== rental.stock && rental.trackingMode === 'individual' && rental.status === 'reserved' &&
            <button className="button button--ghost" onClick={() => select(rental.stock)}>Load matching stock</button>}
          <RentalActions key={rental.status} rental={rental} stock={stock?.reference === rental.stock ? stock : undefined}
            csrf={csrf} changed={changed} />
        </RentalCard>)}</div> : <p>No loans match these filters.</p>}
      </section>
    </>}
  </>;
}
