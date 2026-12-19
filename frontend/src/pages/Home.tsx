import { useEffect } from 'react';
import { getCatalogue } from '../catalogue/data';
import { useRequest } from '../catalogue/useRequest';
import { PublicMotion } from '../components/PublicMotion';
import TrackStory from './TrackStory';
import { Arena } from './home/Arena';
import { ArenaShowcase } from './home/ArenaShowcase';
import { BusinessStory, ClubGuide, CommunityStory, LandingFinish, MembershipStory, TrainingStory } from './home/ClubGuide';
import { Discovery } from './home/Discovery';
import { EcosystemExplorer } from './home/EcosystemExplorer';
import { NextMove } from './home/NextMove';
import { Tagline } from './home/Tagline';
import { VoltStrip } from './home/VoltStrip';
import './home.css';
import './home/cinematic.css';
import './home/editorial.css';

function loadSports(_key: string, signal: AbortSignal) {
  return getCatalogue(new URLSearchParams(), signal);
}

export function Home() {
  const { result, retry } = useRequest('', loadSports);
  const catalogue = result.state === 'ready' ? result.value : null;

  useEffect(() => {
    document.title = 'SportSync | The Athlete’s Operating System';
  }, []);

  return <>
    <Arena sportsCount={catalogue?.sports.length} categoryCount={catalogue?.categories.length} />
    <VoltStrip />
    <EcosystemExplorer />
    <Discovery result={result} retry={retry} />
    <ArenaShowcase />
    <Tagline />
    <TrainingStory />
    <MembershipStory />
    <ClubGuide />
    <TrackStory />
    <BusinessStory />
    <CommunityStory />
    <NextMove />
    <LandingFinish />
    <PublicMotion />
  </>;
}
