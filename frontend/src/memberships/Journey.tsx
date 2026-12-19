import type { CSSProperties } from 'react';
import { BenefitStatus, groupBenefits } from './Benefits';
import type { MembershipPlan } from './data';
import { TrackGeometry } from './MembershipCard';

const chapters = [
  { title: 'Your athlete identity', kinds: ['athlete_pass', 'membership_history'], file: 'athletics-detail',
    alt: 'Two women running on an outdoor track', position: '56% 37%' },
  { title: 'Your training environment', kinds: ['member_access'], file: 'football-discovery',
    alt: 'A football player moving toward the ball on a training pitch', position: '55% 53%' },
  { title: 'Membership benefits', kinds: ['facility_discount', 'coaching_discount'], file: 'badminton-discovery',
    alt: 'A badminton player raising his racket on an indoor court', position: '55% 45%' },
  { title: 'Your sporting journey', kinds: ['booking_priority', 'programme_eligibility'], file: 'swimming-detail',
    alt: 'A swimmer mid-stroke in the pool', position: '63% 52%' },
];

export function MembershipJourney({ plans }: { plans: readonly MembershipPlan[] }) {
  const groups = groupBenefits(plans);
  const known = new Set(chapters.flatMap(({ kinds }) => kinds));
  const visible = chapters.map((chapter, index) => ({
    ...chapter,
    groups: [...chapter.kinds, ...(index === chapters.length - 1 ? [...groups.keys()].filter((kind) => !known.has(kind)) : [])]
      .flatMap((kind) => { const group = groups.get(kind); return group ? [{ ...group, kind }] : []; }),
  })).filter((chapter) => chapter.groups.length > 0);
  if (!visible.length) return null;
  return <section className="member-journey" aria-labelledby="member-journey-title">
    <div className="member-section-heading">
      <h2 id="member-journey-title">More than a membership.</h2>
      <p>Explore the published benefits and their current status. Illustrative sports photography.</p>
    </div>
    <div className="member-stack">
      {visible.map((chapter, index) => <article className="member-stack-card" key={chapter.title}
        style={{ '--member-layer': index } as CSSProperties}>
        <div className="member-stack-art">
          <img src={`/media/editorial/${chapter.file}-small.webp`}
            srcSet={`/media/editorial/${chapter.file}-small.webp 640w, /media/editorial/${chapter.file}.webp ${chapter.file === 'football-discovery' ? 1024 : 1440}w`}
            sizes="(max-width: 760px) 92vw, 44vw" alt={chapter.alt}
            style={{ objectPosition: chapter.position }} loading="lazy" decoding="async" width="640" height="460" />
          <TrackGeometry />
        </div>
        <div className="member-stack-copy">
          <h3>{chapter.title}</h3>
          <ul className="member-benefit-list">
            {chapter.groups.map((group) => <li key={group.kind}>
              <strong>{group.name}</strong>
              {group.variants.map(({ benefit, plans: names }) => <div className="member-journey-variant" key={names.join('/')}>
                <div><span>{names.join(', ')}</span><BenefitStatus benefit={benefit} /></div>
                <p>{benefit.description}</p>
              </div>)}
            </li>)}
          </ul>
        </div>
      </article>)}
    </div>
  </section>;
}
