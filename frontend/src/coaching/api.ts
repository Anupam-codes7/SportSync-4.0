import { authenticatedFetch } from '../identity/authenticatedFetch';
import { PublicRequestError } from '../catalogue/useRequest';
import { IdentityError, type User } from '../identity/api';

export type Option = { slug: string; name: string };
export type StaffOption = Option & { id: number };
export type Qualification = { title: string; issuer: string };
export type CoachLink = { reference: string; displayName: string };
export type Status = 'draft' | 'published' | 'archived';
export const statuses: Record<Status, string> = { draft: 'Draft', published: 'Published', archived: 'Archived' };
export const levels = { beginner: 'Beginner', intermediate: 'Intermediate', advanced: 'Advanced', all_levels: 'All levels' };
export type Level = keyof typeof levels;

export type Coach<O extends Option = Option> = CoachLink & {
  portrait: string; biography: string; experienceYears: number; philosophy: string; focus: string;
  primarySport: O; specializations: O[]; venues: O[]; qualifications: Qualification[]; isSynthetic: boolean;
};
export type Programme<O extends Option = Option> = {
  reference: string; name: string; sport: O; venue: O; description: string; objectives: string; audience: string;
  level: Level; durationMinutes: number | null; coaches: (CoachLink & (O extends StaffOption ? { id: number } : object))[];
  facilities: O[]; isSynthetic: boolean;
};
type StaffRecord = { id: number; status: Status; updatedAt: string };
export type StaffCoach = Coach<StaffOption> & StaffRecord & { editable: boolean; eligibleVenueIds: number[] };
export type StaffProgramme = Programme<StaffOption> & StaffRecord;
export type StaffOptions = {
  venues: (StaffOption & { sports: number[] })[];
  sports: StaffOption[];
  facilities: (StaffOption & { venue: number; sports: number[] })[];
  candidates: { id: number; name: string; venues: number[] }[];
};
export type CoachDirectory = { results: Coach[]; sports: Option[]; venues: Option[] };
export type ProgrammeDirectory = { results: Programme[]; sports: Option[]; venues: Option[]; coaches: CoachLink[] };
export type CoachDetail = { coach: Coach; programmes: Programme[] };
export type StaffCoachDetail = { coach: StaffCoach; programmes: StaffProgramme[] };

export const canManageCoaching = (user: User) => user.isPlatformSuperadmin || user.venueRoles.some((role) => role.role === 'admin');
export const isCoach = (user: User) => user.venueRoles.some((role) => role.role === 'coach');

export async function readCoaching<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await authenticatedFetch('/api/v1/coaching/' + path, { signal });
  if (!response.ok) {
    const body = await response.json().catch(() => undefined);
    throw new PublicRequestError(body?.message ?? 'Coaching services are temporarily unavailable.');
  }
  return response.json() as Promise<T>;
}

export async function saveCoaching<T>(path: string, csrf: string, method: 'POST' | 'PATCH', body: object, requestKey?: string): Promise<T> {
  const response = await authenticatedFetch('/api/v1/coaching/' + path, {
    method, headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf,
      ...(requestKey && { 'Idempotency-Key': requestKey }) }, body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => undefined);
  if (response.ok && data) return data as T;
  throw new IdentityError(data?.message ?? 'Coaching services are temporarily unavailable.', data?.code, data?.fields);
}

export function coachingPath(path: string, filters: Record<string, string>) {
  const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value !== ''));
  return params.size ? path + '?' + params.toString() : path;
}
