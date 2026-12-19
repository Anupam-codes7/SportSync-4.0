import type { User } from '../identity/api';
import type { Option } from './api';
import type { Session } from './Schedules';

export const attendanceLabels = { unmarked: 'Unmarked', present: 'Present', late: 'Late', absent: 'Absent', excused: 'Excused' };
export type AttendanceStatus = keyof typeof attendanceLabels;
export type Attendance = {
  status: AttendanceStatus; revision: number; method: string | null; checkedInAt: string | null; localCheckedInAt: string | null;
};
export type Timing = { classification: 'present' | 'late' | 'early' | 'closed'; opensAt: string; onTimeUntil: string; closesAt: string; ended: boolean };
export type Participant = {
  enrolment: string; name: string; confirmed: boolean; attendance: Attendance;
  events?: { previousStatus: AttendanceStatus; status: AttendanceStatus; method: string; at: string; reason: string; actor: string; checkedInAt: string | null }[];
};
export type Roster = {
  session: Session; permissions: ('admin' | 'mark' | 'desk')[]; timing: Timing;
  summary: Record<AttendanceStatus | 'confirmed' | 'historicalRecorded', number>;
  participants: Participant[]; recent: Participant[]; finalization: { finalizedAt: string; disposition: string; reason?: string; actor?: string } | null;
};
export type AttendanceBoard = {
  sessions: Session[]; venues: (Option & { today: string })[];
  filters: Record<'programmes' | 'sports' | 'coaches', Record<string, string>>;
};
export type AttendanceHistory = {
  results: { enrolment: string; session: Session; attendance: Attendance; cancelled: boolean }[];
  summary: Record<'attended' | 'late' | 'absent' | 'excused', number>;
};
export function canUseDesk(user: User) {
  return user.isPlatformSuperadmin || user.venueRoles.some(({ role }) => role === 'admin' || role === 'receptionist');
}
