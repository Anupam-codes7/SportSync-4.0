import type { CSSProperties, PointerEvent } from 'react';
import { Link } from 'react-router-dom';
import { Brand } from '../components/Brand';
import { Icon } from '../components/Icon';
import { BenefitStatus } from './Benefits';
import { MembershipPrice, Savings } from './Pricing';
import { membershipUrl, venueLabel, type BillingInterval, type MembershipPlan } from './data';

function shine(event: PointerEvent<HTMLElement>) {
  if (event.pointerType !== 'mouse' || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const { left, top } = event.currentTarget.getBoundingClientRect();
  event.currentTarget.style.setProperty('--member-light-x', `${event.clientX - left}px`);
  event.currentTarget.style.setProperty('--member-light-y', `${event.clientY - top}px`);
}

export function TrackGeometry() {
  return <svg aria-hidden="true" viewBox="0 0 520 300" preserveAspectRatio="xMidYMid slice" fill="none">
    <path d="M48 343 286 82q35-38 101-38h159M83 343 306 99q35-38 101-38h139M118 343 326 116q35-38 101-38h119M153 343 346 133q35-38 101-38h99M188 343 366 150q35-38 101-38h79" />
  </svg>;
}

export function MembershipCard({ plan, interval, venue = '', index = 0, selected, select }: {
  plan: MembershipPlan; interval: BillingInterval; venue?: string; index?: number; selected?: boolean; select?: () => void;
}) {
  const appearance = ['titanium-silver', 'championship-gold', 'velocity-blue'].includes(plan.appearance)
    ? plan.appearance : 'velocity-blue';
  const direction = index % 3 - 1;
  return <article className="member-card" data-appearance={appearance} data-selected={selected || undefined}
    style={{ '--member-spread-x': `${direction * -22}px`, '--member-spread-angle': `${direction * -2}deg`,
      '--member-spread-delay': `${Math.min(index, 5) * 55}ms` } as CSSProperties} onPointerMove={shine}>
    <div className="member-card-lines"><TrackGeometry /><span /></div>
    <div className="member-card-head">
      <Brand variant="compact" tone="light" />
      <p>Plan version {plan.version}</p>
    </div>
    {select ? <h3>{plan.name}</h3> : <p className="member-detail-card-title">{plan.name}</p>}
    <div className="member-card-price">
      <MembershipPrice plan={plan} interval={interval} />
      {interval === 'annual' && <Savings plan={plan} />}
    </div>
    <p className="member-card-summary">{plan.summary}</p>
    <p className="member-card-venue">{venueLabel(plan)}{plan.isSynthetic && ' · Provisional demo'}</p>
    {select && <>
      <ul className="member-card-benefits">
        {plan.benefits.slice(0, 4).map((benefit) => <li key={benefit.kind}>
          <span>{benefit.name}</span><BenefitStatus benefit={benefit} />
        </li>)}
      </ul>
      <div className="member-card-actions">
        <button type="button" className="member-card-select" aria-pressed={!!selected}
          onClick={select} aria-label={`Select ${plan.name}`}>Select {plan.name}</button>
        <Link to={membershipUrl(plan.slug, interval, venue)} className="member-card-details">
          {plan.name} details <Icon name="diagonal" size={15} />
        </Link>
      </div>
    </>}
  </article>;
}
