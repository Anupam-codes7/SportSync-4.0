import { getArenaArt } from './arenaArt';
import { getSceneMedia } from './arenaMedia';
import { SportGeometry } from './SportGeometry';

function ArenaTrajectory() {
  const geometry = getArenaArt('athletics');
  return <svg aria-hidden="true" focusable="false" className="arena-geometry"
    viewBox="0 0 800 500" preserveAspectRatio="none">
    <ellipse className="arena-orbit" cx="431" cy="240" rx="367" ry="137" transform="rotate(-19 431 240)" vectorEffect="non-scaling-stroke" />
    <ellipse className="arena-orbit arena-orbit--outer" cx="431" cy="240" rx="385" ry="153" transform="rotate(-19 431 240)" vectorEffect="non-scaling-stroke" />
    {geometry && <>
      <path className="arena-guide" d={geometry.guides} vectorEffect="non-scaling-stroke" />
      <path className="arena-trajectory" d={geometry.trajectory} vectorEffect="non-scaling-stroke" />
    </>}
  </svg>;
}

export function AthleteComposition() {
  const foreground = getSceneMedia('athletics')?.foreground;

  return <figure className="arena-composition">
    <div className="arena-outline" aria-hidden="true">PLAY</div>
    <SportGeometry shape="lanes" className="hero-lanes" />
    <ArenaTrajectory />
    {foreground && <picture className="arena-athlete">
      <source media="(max-width: 760px)" srcSet={foreground.mobile} />
      <img src={foreground.desktop} width={foreground.width} height={foreground.height}
        alt="An Indian woman and man sprinting" decoding="async" fetchPriority="high" />
    </picture>}
    <figcaption>Generated sports illustration</figcaption>
  </figure>;
}
