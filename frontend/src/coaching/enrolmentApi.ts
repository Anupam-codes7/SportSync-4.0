import { useRef, useState } from 'react';
import { IdentityError } from '../identity/api';
import { saveCoaching } from './api';
import type { Session } from './Schedules';
import type { Attendance } from './attendanceApi';

export const enrolmentStatuses = {
  confirmed: 'Confirmed', waitlisted: 'Waitlisted', customer_cancelled: 'Cancelled by customer',
  staff_cancelled: 'Cancelled by staff', session_cancelled: 'Session cancelled', withdrawn: 'Waitlist withdrawn',
  ineligible: 'Waitlist eligibility ended', expired: 'Waitlist expired',
};
export type EnrolmentStatus = keyof typeof enrolmentStatuses;
export type Availability = {
  capacity: number | null; confirmedCount: number; availableSeats: number | null;
  open: boolean; canJoinWaitlist: boolean; queueHasPriority: boolean;
};
export type Ticket = {
  reference: string; status: EnrolmentStatus; createdAt: string; updatedAt: string; confirmedAt: string | null;
  promotedAt: string | null; waitlistPosition: number | null; canCancel: boolean; isSynthetic: boolean; dispositionReason?: string;
  attendance?: Attendance | null;
};
export type TicketDetails = Ticket & { session: Session };
export type RosterTicket = Ticket & {
  customerName: string; customerId: number;
  events: { from: EnrolmentStatus | ''; to: EnrolmentStatus; reason: string; at: string; actorId: number | null }[];
};
export type PublicTraining = { session: Session; availability: Availability };
export type Roster = PublicTraining & { results: RosterTicket[]; facilityLimit: number };
export type CustomerEligibility = {
  enrolment: Ticket | null; availability: Availability; eligibility: { allowed: boolean; message: string };
};
export type JoinAction = 'enrol' | 'waitlist';
export type Written = { enrolment: Ticket; availability: Availability };

export function useEnrolmentMutation(csrf: string) {
  const [error, setError] = useState<IdentityError>();
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const keys = useRef(new Map<string, string>());
  async function run<T>(path: string, method: 'POST' | 'PATCH', body: object, idempotent = true) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError(undefined);
    const signature = JSON.stringify([path, method, body]);
    try {
      if (idempotent && !keys.current.has(signature)) keys.current.set(signature, crypto.randomUUID());
      const result = await saveCoaching<T>(path, csrf, method, body, keys.current.get(signature));
      keys.current.delete(signature);
      return result;
    } catch (failure) {
      setError(failure instanceof IdentityError ? failure : new IdentityError('Enrolment is temporarily unavailable. Retry this request.'));
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }
  return { run, error, busy, clear: () => setError(undefined) };
}
