import { authenticatedFetch } from '../identity/authenticatedFetch';

export type SportsRef = { slug: string; name: string };
export type ClubImage = { url: string; alt: string };
export type Hours = { weekday: number; opens: number; closes: number };
export type ScheduleException = {
  date: string; kind: 'closure' | 'maintenance' | 'special_hours'; opens?: number; closes?: number;
};
export type FacilityDraft = {
  clientKey?: string;
  exceptions?: ScheduleException[];
  name: string; description: string; type: string; setting: string;
  capacity: number; slotMinutes: number; published: boolean; sports: string[]; hours: Hours[];
};
export type Profile = {
  name: string; description: string; email: string; phone: string; address: string;
  city: string; locality: string; state: string; pin: string; country: string; timeZone: string; sports: string[];
};
export type Draft = Profile & { ownerName: string; ownerPhone: string; legalName: string; facilities: FacilityDraft[] };
export type Application = {
  reference: string; version: number; name: string; status: string; venue: string | null;
  draft: Partial<Draft>; history: { action: string; status: string; note: string; at: string }[];
  images: Record<string, ClubImage>;
};
export type Club = Omit<Profile, 'sports'> & {
  slug: string; isSynthetic: boolean; sports: SportsRef[]; images: Record<string, ClubImage>;
  facilities: (SportsRef & {
    type: string; image?: string | null; imageAlt?: string | null; sports?: SportsRef[];
    operatingHours?: { weekday: number; opensMinute: number; closesMinute: number }[];
  })[];
  count?: number; next?: string | null; previous?: string | null;
};
export type Workspace = {
  club: Club; reference: string; facilities: (FacilityDraft & { slug: string })[];
  staff: { email: string; role: string }[];
  reservations: { reference: string; facility: string; status: string; startsAt: string; canCancel?: boolean }[];
};

function errorText(value: unknown): string {
  if (typeof value === 'string') return value;
  if (!value || typeof value !== 'object') return '';
  if (Array.isArray(value)) return value.map(errorText).filter(Boolean).join(' ');
  const fields = value as Record<string, unknown>;
  if (typeof fields.message === 'string') return fields.message;
  if (typeof fields.detail === 'string') return fields.detail;
  return Object.entries(fields).map(([key, error]) => [key === 'non_field_errors' ? '' : key, errorText(error)].filter(Boolean).join(' — ')).join(' ');
}

export async function clubRequest<T>(
  path: string,
  { signal, csrf, method = 'GET', data }: { signal?: AbortSignal; csrf?: string; method?: 'GET' | 'POST' | 'PATCH'; data?: object } = {},
): Promise<T> {
  const form = data instanceof FormData;
  const response = await authenticatedFetch('/api/v1/' + path, {
    method, signal, credentials: 'same-origin',
    ...(method === 'GET' ? {} : {
      headers: { 'X-CSRFToken': csrf ?? '', ...(form ? {} : {'Content-Type': 'application/json'}) },
      body: form ? data : JSON.stringify(data ?? {}),
    }),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok || payload === null) throw new Error(errorText(payload) || 'The club service is temporarily unavailable.');
  return payload as T;
}

export const statusNames: Record<string, string> = {
  draft: 'Draft', submitted: 'Submitted', review: 'Under review', changes: 'Changes requested',
  approved: 'Approved', rejected: 'Rejected', suspended: 'Suspended',
};

export const blankFacility: FacilityDraft = {
  name: '', description: '', type: 'court', setting: 'indoor', capacity: 4,
  slotMinutes: 60, published: true, sports: [], hours: [],
};
