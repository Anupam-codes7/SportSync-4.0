import { PublicRequestError } from '../catalogue/useRequest';
import { getCatalogue } from '../catalogue/data';

const api = '/api/v1/';
export const facilityTypes = [['pitch', 'Pitch'], ['court', 'Court'], ['pool', 'Pool'], ['track', 'Track'], ['other', 'Other']] as const;
type SportRef = { slug: string; name: string };
type Hours = { opensMinute: number; closesMinute: number };
export type Venue = SportRef & { description: string; timeZone: string; isSynthetic: boolean; sports: SportRef[] };
export type Facility = Venue & {
  venue: SportRef & { city?: string; locality?: string }; type: string; participantCapacity: number; bookableUnits: number; slotMinutes: number;
  amenities: string[]; image: string | null; imageAlt: string | null; operatingHours: (Hours & { weekday: number })[];
};
export type Slot = { startsAt: string; endsAt: string; localStartsAt: string; localEndsAt: string };
export type BookingSlot = Slot & { scheduleEligible: boolean; policyEligible: boolean; occupied: boolean; bookable: boolean };
export type BookingAvailability = {
  venueSlug: string; facilitySlug: string; date: string; timeZone: string; mode: 'reservation_aware';
  status: 'available' | 'closed' | 'no_slots'; effectiveHours: Hours[];
  bookableCount: number; slots: BookingSlot[];
};
type Page = { count: number; next: string | null; previous: string | null };
export const facilityPageSize = 8;

function record(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}
function ref(value: unknown): boolean {
  return record(value) && typeof value.name === 'string' && typeof value.slug === 'string';
}
function venue(value: unknown): value is Venue {
  return record(value) && ref(value) && typeof value.description === 'string' && typeof value.timeZone === 'string'
    && typeof value.isSynthetic === 'boolean' && Array.isArray(value.sports) && value.sports.every(ref);
}
function localMedia(value: unknown) {
  return value === null || typeof value === 'string' && /^(?:\/media\/(?:[\w-]+\/)*[\w-]+\.(webp|avif|jpg|jpeg|png)|\/api\/v1\/clubs\/media\/[0-9a-f-]{36}\/)$/i.test(value);
}
function hours(value: unknown): boolean {
  return record(value) && Number.isInteger(value.opensMinute) && Number.isInteger(value.closesMinute);
}
function facility(value: unknown): value is Facility {
  if (!record(value) || !venue(value)) return false;
  const data = value as Facility;
  return ref(data.venue) && typeof data.type === 'string' &&
    [data.participantCapacity, data.bookableUnits, data.slotMinutes].every(Number.isInteger)
    && Array.isArray(data.amenities) && data.amenities.every((item) => typeof item === 'string') && localMedia(data.image)
    && (data.imageAlt === null || typeof data.imageAlt === 'string') && Array.isArray(data.operatingHours)
    && data.operatingHours.every((period) => hours(period) && Number.isInteger(period.weekday));
}
function availability(value: unknown): value is BookingAvailability {
  return record(value) && value.mode === 'reservation_aware' && ['available', 'closed', 'no_slots'].includes(String(value.status))
    && Number.isSafeInteger(value.bookableCount)
    && ['date', 'timeZone', 'venueSlug', 'facilitySlug'].every((key) => typeof value[key] === 'string')
    && Array.isArray(value.effectiveHours) && value.effectiveHours.every(hours)
    && Array.isArray(value.slots) && value.slots.every((slot: unknown) => record(slot) &&
      ['startsAt', 'endsAt', 'localStartsAt', 'localEndsAt'].every((key) =>
        typeof slot[key] === 'string' && Number.isFinite(Date.parse(slot[key]))) &&
      ['scheduleEligible', 'policyEligible', 'occupied', 'bookable'].every((key) => typeof slot[key] === 'boolean'));
}

async function get(path: string, signal: AbortSignal): Promise<unknown> {
  const response = await fetch(api + path, { signal });
  if (response.status === 404) return null;
  if (!response.ok) throw new PublicRequestError('Facility information is temporarily unavailable. Try again.');
  return response.json().catch(() => undefined);
}
function malformed(): never {
  throw new PublicRequestError('The facility service sent an unexpected response. Try again.');
}
async function list<T>(
  path: string, key: 'facilities' | 'venues', validate: (value: unknown) => value is T, signal: AbortSignal,
): Promise<{ entries: T[]; count: number; next: string | null; previous: string | null }> {
  const data = await get(path, signal);
  if (!record(data) || !Array.isArray(data[key]) || !data[key].every(validate) || !Number.isSafeInteger(data.count)
    || ![data.next, data.previous].every((link) => link === null || typeof link === 'string')) malformed();
  const page = data as unknown as Page;
  return { entries: data[key] as T[], count: page.count, next: page.next, previous: page.previous };
}
export const facilityId = (entry: Facility) => entry.venue.slug + '/' + entry.slug;
export const facilityResource = (venue: string, facility: string) => '/venues/' + encodeURIComponent(venue) + '/facilities/' + encodeURIComponent(facility);
export const facilityPath = (entry: Facility) => facilityResource(entry.venue.slug, entry.slug);
export const bookingPath = (entry: Facility, date?: string) => facilityPath(entry) + '/book' + (date ? '?date=' + encodeURIComponent(date) : '');
export const slotTime = (stamp: string) => stamp.slice(11, 16);
export const slotState = (slot: BookingSlot) => slot.occupied ? 'Occupied' : slot.bookable ? 'Available' : 'Outside booking policy';
export const typeLabel = (value: string) => facilityTypes.find(([key]) => key === value)?.[1] ?? value;

export async function getFacilities(key: string, signal: AbortSignal) {
  const query = new URLSearchParams(key);
  const search = query.get('q')?.trim().toLocaleLowerCase();
  query.delete('q');
  if (!search) {
    query.set('limit', String(facilityPageSize));
    return list('facilities/?' + query, 'facilities', facility, signal);
  }
  // The public API supports filters but has no text parameter. Search all matching pages on demand.
  const offset = Number(query.get('offset') ?? 0);
  query.set('limit', '50');
  const matching: Facility[] = [];
  for (let start = 0;; start += 50) {
    query.set('offset', String(start));
    const page = await list('facilities/?' + query, 'facilities', facility, signal);
    matching.push(...page.entries.filter((entry) => [
      entry.name, entry.venue.name, entry.description, typeLabel(entry.type), ...entry.amenities, ...entry.sports.map((sport) => sport.name),
    ].some((text) => text.toLocaleLowerCase().includes(search))));
    if (!page.next || !page.entries.length) break;
  }
  return { entries: matching.slice(offset, offset + facilityPageSize), count: matching.length,
    next: offset + facilityPageSize < matching.length ? 'next' : null, previous: offset > 0 ? 'previous' : null };
}
export async function getVenues(key: string, signal: AbortSignal) {
  return list('venues/?limit=50&offset=' + key, 'venues', venue, signal);
}
export async function getFilterOptions(_key: string, signal: AbortSignal) {
  const [first, sports] = await Promise.all([getVenues('0', signal), getCatalogue(new URLSearchParams('sort=name'), signal)]);
  const venues = [...first.entries];
  let next = first.next;
  while (next) {
    const page = await getVenues(String(venues.length), signal);
    if (!page.entries.length) break;
    venues.push(...page.entries);
    next = page.next;
  }
  return { venues, sports: sports.sports };
}
export async function getVenue(slug: string, signal: AbortSignal) {
  const data = await get('venues/' + encodeURIComponent(slug) + '/', signal);
  return data === null || venue(data) ? data : malformed();
}
export async function getFacility(path: string, signal: AbortSignal) {
  const data = await get(path.slice(1) + '/', signal);
  return data === null || facility(data) ? data : malformed();
}
export async function getAvailability(key: string, signal: AbortSignal) {
  const [path, day] = key.split('?');
  const data = await get(path.slice(1) + '/booking-availability/?date=' + encodeURIComponent(day), signal);
  return availability(data) && data.date === day ? data : malformed();
}
export async function getRelated(key: string, signal: AbortSignal) {
  return list('venues/' + encodeURIComponent(key) + '/facilities/?limit=8', 'facilities', facility, signal);
}
