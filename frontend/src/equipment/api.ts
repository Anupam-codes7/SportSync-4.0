import { authenticatedFetch } from '../identity/authenticatedFetch';
import { useRef, useState } from 'react';
import { PublicRequestError } from '../catalogue/useRequest';
import { IdentityError, type User } from '../identity/api';

export type Option = { name: string; slug: string };
export type Venue = Option & { timeZone: string; isSynthetic: boolean };
export type Item = Option & { reference: string; trackingMode: 'individual' | 'bulk'; category: string; description: string;
  brandModel: string; image: string; imageAlt: string; isSynthetic: boolean; sports: Option[]; status?: string;
  specifications: { label: string; value: string }[]; hotspots: { label: string; detail: string; angle: number }[] };
export type Stock = { reference: string; venue: Venue; availableQuantity: number };
export type Inventory = { reference: string; venue: Venue; item: Item; active: boolean; metrics: Record<string, number | string> };
export type Rental = { reference: string; stock: string; item: string; itemReference: string; trackingMode: Item['trackingMode'];
  venue: Venue; status: string; overdue: boolean; quantity: number; issuedQuantity: number; returnedQuantity: number;
  damagedReturnedQuantity: number; outstandingQuantity: number; startsAt: string; dueAt: string; issuedAt: string | null;
  returnedAt: string | null; canCancel: boolean; reservation: string | null; enrolment: string | null; customer?: string;
  assets?: { code: string; returned: boolean }[] };
export const conditions = ['new', 'good', 'fair', 'worn', 'damaged'];
export const rentalStatuses = ['reserved', 'issued', 'returned', 'cancelled', 'expired', 'overdue'];
export const staffEquipment = (user: User) => user.isPlatformSuperadmin || user.venueRoles.some(({ role }) => ['admin', 'receptionist', 'coach'].includes(role));
const base = '/api/v1/equipment/';

export async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await authenticatedFetch(base + path, { signal });
  const data = await response.json().catch(() => undefined);
  if (!response.ok || !data) throw new PublicRequestError(data?.message ?? 'Equipment services are temporarily unavailable.');
  return data as T;
}

type EquipmentCatalogue = { results: Item[]; categories: string[]; sports: Option[]; venues: Venue[] };
type EquipmentDetail = { item: Item; venues: Stock[] };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function hasStrings(value: Record<string, unknown>, keys: readonly string[]) {
  return keys.every((key) => typeof value[key] === 'string');
}

function isList<T>(value: unknown, isEntry: (entry: unknown) => entry is T): value is T[] {
  return Array.isArray(value) && value.every(isEntry);
}

function isOption(value: unknown): value is Option {
  return isRecord(value) && hasStrings(value, ['slug', 'name']);
}

function isVenue(value: unknown): value is Venue {
  return isRecord(value) && hasStrings(value, ['slug', 'name', 'timeZone']) && typeof value.isSynthetic === 'boolean';
}

function isItem(value: unknown): value is Item {
  return isRecord(value)
    && hasStrings(value, ['reference', 'slug', 'name', 'category', 'description', 'brandModel', 'image', 'imageAlt'])
    && (value.trackingMode === 'bulk' || value.trackingMode === 'individual') && typeof value.isSynthetic === 'boolean'
    && isList(value.sports, isOption)
    && Array.isArray(value.specifications) && value.specifications.every((entry) => isRecord(entry) && hasStrings(entry, ['label', 'value']))
    && Array.isArray(value.hotspots) && value.hotspots.every((entry) => isRecord(entry) && hasStrings(entry, ['label', 'detail']) && typeof entry.angle === 'number');
}

function isStock(value: unknown): value is Stock {
  return isRecord(value) && typeof value.reference === 'string' && isVenue(value.venue) && typeof value.availableQuantity === 'number';
}

function invalidEquipmentResponse() {
  return new PublicRequestError('We received an unexpected equipment response. Please try again.');
}

export async function readEquipmentCatalogue(path: string, signal: AbortSignal): Promise<EquipmentCatalogue> {
  const data = await read<unknown>(path, signal);
  if (!isRecord(data) || !isList(data.results, isItem) || !isList(data.sports, isOption) || !isList(data.venues, isVenue)
    || !isList(data.categories, (entry): entry is string => typeof entry === 'string')) throw invalidEquipmentResponse();
  return { results: data.results, categories: data.categories, sports: data.sports, venues: data.venues };
}

export async function readEquipmentDetail(path: string, signal: AbortSignal): Promise<EquipmentDetail> {
  const data = await read<unknown>(path, signal);
  if (!isRecord(data) || !isItem(data.item) || !isList(data.venues, isStock)) throw invalidEquipmentResponse();
  return { item: data.item, venues: data.venues };
}

export function useEquipmentWrite(csrf: string) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const keys = useRef(new Map<string, string>());
  async function run<T>(path: string, body: object, method = 'POST') {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError('');
    const signature = JSON.stringify([path, method, body]);
    try {
      if (!keys.current.has(signature)) keys.current.set(signature, crypto.randomUUID());
      const response = await authenticatedFetch(base + path, { method, headers: { 'Content-Type': 'application/json',
        'X-CSRFToken': csrf, 'Idempotency-Key': keys.current.get(signature)! }, body: JSON.stringify(body) });
      const responseData = await response.json().catch(() => undefined);
      if (!response.ok || !responseData) throw new IdentityError([responseData?.message,
        ...Object.values(responseData?.fields ?? {}).flat()].filter(Boolean).join(' ') || 'Equipment services are temporarily unavailable.');
      keys.current.delete(signature);
      return responseData as T;
    } catch (failure) {
      setError(failure instanceof IdentityError ? failure.message : 'The request could not be verified. Try again.');
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return { run, busy, error, setError };
}

export function search(path: string, values: Record<string, string>) {
  const params = new URLSearchParams(Object.entries(values).filter(([, value]) => value));
  return params.size ? path + '?' + params : path;
}
