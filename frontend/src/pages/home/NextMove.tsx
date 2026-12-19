import { LandingHeading, LandingLink } from './LandingParts';
import FlowingMenu from './react-bits/FlowingMenu';
import { useCarouselMode } from './useCarouselMode';
import { SportGeometry } from './SportGeometry';

const destinations = [
  { text: 'Find your sport', link: '/sports', image: '/media/landing/hockey-action-small.webp' },
  { text: 'Book your arena', link: '/facilities', image: '/media/landing/arena-interior-small.webp' },
  { text: 'Train with experts', link: '/coaches', image: '/media/landing/coaching-community-small.webp' },
  { text: 'Become a member', link: '/memberships', image: '/media/editorial/athletics-detail-small.webp' },
  { text: 'Enter the competition', link: '/events', image: '/media/basketball-spotlight-small.webp' },
];

export function NextMove() {
  const mode = useCarouselMode();
  const fallback = <nav aria-label="Your next move"><ul className="next-move-links">
    {destinations.map(({ text, link }) => <li key={link}><LandingLink to={link}>{text}</LandingLink></li>)}
  </ul></nav>;

  return <section className="landing-band landing-band--surface next-move" aria-labelledby="next-move-heading">
    <div className="wrap">
      <SportGeometry shape="lanes" className="next-move-lanes" />
      <LandingHeading id="next-move-heading" label="SportSync" title="Your next move." />
      {mode !== 'static' ?
        <FlowingMenu items={destinations} ariaLabel="Your next move" align="left" showArrow speed={60}
          stretch={0.6} magnet={0.25} followCursor={0.4} textColor="var(--text-primary)" bgColor="var(--surface)"
          marqueeBgColor="var(--electric-volt)" marqueeTextColor="var(--obsidian)" borderColor="var(--border-subtle)" intro={false} />
        : fallback}
    </div>
  </section>;
}
