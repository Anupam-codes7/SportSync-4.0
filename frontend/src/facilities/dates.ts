export function localToday(zone: string) {
  const parts = new Intl.DateTimeFormat('en', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' })
    .formatToParts(new Date());
  return ['year', 'month', 'day'].map((field) => parts.find((part) => part.type === field)?.value).join('-');
}

export function shiftDay(day: string, days: number) {
  const date = new Date(day + 'T00:00:00Z');
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

export const bookingDays = 30;

export function validDay(value: string | null, min: string, max: string): value is string {
  return !!value && /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value) && value >= min && value <= max
    && Number.isFinite(Date.parse(value)) && shiftDay(value, 0) === value;
}

export const dateLabel = (day: string, options: Intl.DateTimeFormatOptions = {
  weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
}) => new Intl.DateTimeFormat('en-IN', { ...options, timeZone: 'UTC' }).format(new Date(day + 'T00:00:00Z'));
