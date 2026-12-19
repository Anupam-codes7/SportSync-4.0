import { useState } from 'react';
import { Icon } from '../../components/Icon';
import { LandingChoices, LandingHeading, LandingLink } from './LandingParts';

const intentions = [
  ['play', 'Play casually', 'ball'],
  ['learn', 'Learn', 'target'],
  ['compete', 'Compete', 'medal'],
  ['active', 'Stay active', 'pulse'],
  ['club', 'Join a club', 'people'],
  ['venue', 'Manage a venue', 'venue'],
] as const;
type Intention = (typeof intentions)[number][0];
type Step = readonly [name: string, description: string, link: string, path: string];

const journeys: Record<Intention, readonly Step[]> = {
  play: [
    ['Pick a sport', 'Find something you enjoy or try a new discipline.', 'Explore sports', '/sports'],
    ['Find a place', 'Compare facilities and check the venue schedule.', 'Find a facility', '/facilities'],
    ['Play together', 'Find a club event that suits your schedule.', 'Browse events', '/events'],
  ],
  learn: [
    ['Find a coach', 'Browse coach profiles by sport and experience.', 'Meet the coaches', '/coaches'],
    ['Choose a programme', 'Find a training programme at your level.', 'Explore programmes', '/programmes'],
    ['See your progress', 'Review recorded sessions and achievements in your account.', 'View progress', '/account/progress'],
  ],
  compete: [
    ['Choose a discipline', 'Explore the sports you can train for and play.', 'Browse sports', '/sports'],
    ['Build a training plan', 'Find sport-specific training and coaching.', 'Find programmes', '/programmes'],
    ['Enter an event', 'See published competitions and registration details.', 'Find events', '/events'],
  ],
  active: [
    ['Choose your activity', 'Discover disciplines that fit your routine.', 'Explore sports', '/sports'],
    ['Make time to play', 'Find a bookable space near your usual training time.', 'Browse facilities', '/facilities'],
    ['Keep a record', 'Follow your recorded training milestones.', 'View progress', '/account/progress'],
  ],
  club: [
    ['Explore membership', 'Compare published club plans and terms.', 'Compare plans', '/memberships'],
    ['Meet fellow players', 'Find club sessions and community events.', 'Browse events', '/events'],
    ['Open Athlete Pass', 'See your membership status and pass in your account.', 'Open Athlete Pass', '/account?section=memberships'],
  ],
  venue: [
    ['Explore operations', 'See how SportSync handles reservations, participation and reporting.', 'View venue operations', '/#home-business'],
    ['See facility discovery', 'Review the schedule and information athletes see.', 'Browse facilities', '/facilities'],
    ['Go to your workspace', 'Open the account that grants access to your assigned venue tools.', 'Open your account', '/account'],
  ],
};

export function EcosystemExplorer() {
  const [intention, setIntention] = useState<Intention>('play');
  const [departing, setDeparting] = useState<{ intention: Intention }>();

  function choose(next: Intention) {
    if (next === intention) return;
    setDeparting(matchMedia('(prefers-reduced-motion: no-preference)').matches ? { intention } : undefined);
    setIntention(next);
  }

  function cards(route: Intention, outgoing = false) {
    return journeys[route].map(([name, description, link, path], index) => <li key={name}>
      <div className="journey-route-markers" aria-hidden="true">
        <span className="journey-route-marker">0{index + 1}</span><Icon name="arrow" size={18} />
      </div>
      <h3>{name}</h3>
      <p>{description}</p>
      {outgoing ? <span className="text-link">{link}<Icon name="diagonal" size={17} /></span> :
        <LandingLink to={path}>{link}</LandingLink>}
    </li>);
  }

  return <section className="landing-band ecosystem-band" id="home-ecosystem" tabIndex={-1} aria-labelledby="journey-builder-title">
    <div className="wrap">
      <LandingHeading id="journey-builder-title" label="The SportSync journey" title="Your game. Your journey."
        lines={['Your game.', 'Your journey.']}>
        Choose what you want to do and follow the steps that fit.
      </LandingHeading>
      <LandingChoices label="What would you like to do?" options={intentions} value={intention} onSelect={choose} variant="card" />
      <div className="journey-layers">
        <ol className="journey-route" key={intention} aria-label="Your suggested steps">{cards(intention)}</ol>
        {departing && <ol className="journey-route journey-route--departing" key={'out-' + departing.intention} aria-hidden="true" inert
          onAnimationEnd={(event) => {
            if (event.target === event.currentTarget) setDeparting((current) => current === departing ? undefined : current);
          }}>{cards(departing.intention, true)}</ol>}
      </div>
    </div>
  </section>;
}
