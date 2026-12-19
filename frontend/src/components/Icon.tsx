const paths = {
  arrow: 'M4 12h15m-6-6 6 6-6 6',
  diagonal: 'M6 18 18 6M8 6h10v10',
  chevron: 'm9 5 7 7-7 7',
  menu: 'M4 7h16M4 12h16M4 17h16',
  search: 'M20 20l-4-4m2-5a7 7 0 1 1-14 0 7 7 0 0 1 14 0Z',
  appearance: 'M12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6 7 7m10 10 1.4 1.4m-12.8 0L7 17m10-10 1.4-1.4M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
  pause: 'M9 5v14m6-14v14',
  play: 'm9 5 11 7-11 7Z',
  close: 'm6 6 12 12m0-12L6 18',
  ball: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 5 4 3-1.5 5h-5L8 11l4-3Zm0-5v5m4 3 4-2m-5.5 7 2.5 4m-7.5-4L7 20m1-9L4 9',
  target: 'M21 12a9 9 0 1 1-9-9m5 9a5 5 0 1 1-5-5m0 5 8-8m-4 0h4v4',
  medal: 'm8 3 4 7m4-7-4 7m0 0a5 5 0 1 0 0 10 5 5 0 0 0 0-10Z',
  pulse: 'M3 12h4l3-6 4 12 3-6h4',
  people: 'M16 11a3 3 0 1 0-6 0 3 3 0 0 0 6 0ZM7 20v-1a5 5 0 0 1 5-5h2a5 5 0 0 1 5 5v1M7 8a2 2 0 1 0 0 4m-3 7v-1a4 4 0 0 1 2-3',
  venue: 'M3 21h18M5 21V8l7-5 7 5v13m-9 0v-6h4v6m-5-10h6',
  court: 'M3 5h18v14H3zM12 5v14M3 12h18',
  pitch: 'M3 5h18v14H3zM12 5v14m0-10a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z',
  pool: 'M3 12q2-3 4 0t4 0 4 0 4 0 3 0M3 17q2-3 4 0t4 0 4 0 4 0 3 0M7 8V4m6 4V4M7 6h6',
  track: 'M7 6h10a6 6 0 0 1 0 12H7A6 6 0 0 1 7 6Zm0 3h10a3 3 0 0 1 0 6H7a3 3 0 0 1 0-6Z',
  calendar: 'M5 5h14v16H5zm0 5h14M8 3v4m8-4v4m-7 7h2m2 0h2m-6 3h2',
  check: 'm5 12 4 4L19 6',
  system: 'M3 4h18v13H3zM8 21h8m-4-4v4',
  moon: 'M20 15A8 8 0 0 1 9 4a8 8 0 1 0 11 11Z',
};

export type IconName = keyof typeof paths;

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>;
}
