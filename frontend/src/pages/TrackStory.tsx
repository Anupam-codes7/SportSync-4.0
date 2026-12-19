import { Link } from 'react-router-dom';

const lanes = 'M-30 119C96 119 141 35 256 35S426 144 544 131 722 52 841 72M-30 138C97 138 148 54 256 54S427 163 546 150 724 71 841 91M-30 157C111 157 150 73 256 73S428 182 548 169 726 90 841 110';
const middleLane = 'M-30 138C97 138 148 54 256 54S427 163 546 150 724 71 841 91';
const milestones = [[65, 123], [194, 65], [323, 78], [468, 135], [605, 131], [747, 96]];
const steps = [
  { title: 'Discover', detail: 'Find a discipline by setting and playing format.', to: '/sports' },
  { title: 'Play', detail: 'Choose a venue and check its bookable times.', to: '/facilities' },
  { title: 'Train', detail: 'Find a coach or join a structured programme.', to: '/programmes' },
  { title: 'Compete', detail: 'Explore club events and enter when eligible.', to: '/events' },
  { title: 'Grow', detail: 'Review your finalized participation and achievements.', to: '/account/progress' },
  { title: 'Belong', detail: 'Explore memberships and see which plan fits.', to: '/memberships' },
];

export default function TrackStory() {
  return (
    <section className="track-story" id="track" tabIndex={-1} aria-labelledby="track-title">
      <div className="wrap track-story-inner">
        <header>
          <p className="eyebrow">The Track</p>
          <h2 id="track-title">Ready to play?</h2>
        </header>
        <svg viewBox="0 0 820 210" preserveAspectRatio="none" aria-hidden="true">
          <path className="journey-lanes" d={lanes} vectorEffect="non-scaling-stroke" />
          <path className="journey-progress" d={middleLane} strokeDasharray="1 1" pathLength="1" vectorEffect="non-scaling-stroke" />
          {milestones.map(([x, y]) => (
            <circle className="journey-marker" key={x} cx={x} cy={y} r="5" vectorEffect="non-scaling-stroke" />
          ))}
        </svg>
        <ol role="list">
          {steps.map((step) => <li key={step.title}><h3><Link to={step.to}>{step.title}</Link></h3><p>{step.detail}</p></li>)}
        </ol>
      </div>
    </section>
  );
}
