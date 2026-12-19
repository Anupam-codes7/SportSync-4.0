import { authenticatedFetch } from '../identity/authenticatedFetch';
import { useRef, useState } from 'react';
import { PublicRequestError } from '../catalogue/useRequest';
import type { User } from '../identity/api';

export type EventRecord = {
  reference: string; title: string; description: string; category: string; categoryLabel: string;
  organizer: string; eligibility: string; sport: { slug: string; name: string }; sportId: number;
  venue: { slug: string; name: string }; facility: { id: number; name: string };
  startsAt: string; endsAt: string; opensAt: string; closesAt: string; timeZone: string;
  capacity: number; available: number; registrationStatus: string; status: string;
  featured: boolean; synthetic: boolean; revision: number;
};
export type RegistrationRow = {
  reference: string; status: string; checkedInAt: string | null; promotedAt: string | null;
  canCancel: boolean; position?: number; event: EventRecord; customer?: string;
};
export type Page<T> = { results: T[]; next: number | null };
export type Options = [string, string][];
const base = '/api/v1/events/';

export const canUseEvents = (user: User) => user.isPlatformSuperadmin ||
  user.venueRoles.some(({ role }) => role === 'admin' || role === 'receptionist');

export async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await authenticatedFetch(base + path, { signal, cache: 'no-store' });
  const data = await response.json().catch(() => undefined);
  if (!response.ok || !data) throw new PublicRequestError(data?.message ?? 'Events are temporarily unavailable.');
  return data as T;
}

export function useWrite(csrf: string) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const key = useRef({ signature: '', value: '' });

  async function run<T>(path: string, body: object, method = 'POST') {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError('');
    const signature = JSON.stringify([path, body, method]);
    if (key.current.signature !== signature) key.current = { signature, value: crypto.randomUUID() };
    try {
      const response = await authenticatedFetch(base + path, { method, headers: { 'Content-Type': 'application/json',
        'X-CSRFToken': csrf, 'Idempotency-Key': key.current.value }, body: JSON.stringify(body) });
      const data = await response.json();
      if (!response.ok) throw new Error([data.message, ...Object.values(data.fields ?? {}).flat()].filter(Boolean).join(' '));
      key.current = { signature: '', value: '' };
      return data as T;
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to save the event operation.');
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }
  return { run, busy, error };
}

export function displayTime(value: string, timeZone: string) {
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone }).format(new Date(value));
}

export function wallTime(value: string, timeZone: string) {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {
    timeZone, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(new Date(value)).map(({ type, value }) => [type, value]));
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}
