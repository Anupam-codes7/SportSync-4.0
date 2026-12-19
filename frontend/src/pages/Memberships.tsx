import { useEffect } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { checkoutPath } from '../commerce/api';
import { Icon } from '../components/Icon';
import { BenefitList, BenefitStatus, groupBenefits } from '../memberships/Benefits';
import { getMembershipDetail, getMembershipPlans, membershipUrl, venueLabel, type BillingInterval, type MembershipPlan } from '../memberships/data';
import { MembershipCard, TrackGeometry } from '../memberships/MembershipCard';
import { MembershipJourney } from '../memberships/Journey';
import { annualSavings, BillingToggle, MembershipPrice, Savings } from '../memberships/Pricing';
import './memberships.css';

function useMembershipLocation() {
  const location = useLocation();
  const navigate = useNavigate();
  const params = new URLSearchParams(location.search);
  const interval: BillingInterval = params.get('billing') === 'annual' ? 'annual' : 'monthly';
  const venue = params.get('venue') ?? '';
  const selected = params.get('plan');
  function update(key: 'billing' | 'plan', value: string) {
    const next = new URLSearchParams(location.search);
    if (!value || key === 'billing' && value === 'monthly') next.delete(key);
    else next.set(key, value);
    navigate({ search: next.toString(), hash: location.hash }, { preventScrollReset: true });
  }
  return { interval, venue, selected, hash: location.hash, chooseInterval: (value: BillingInterval) => update('billing', value),
    choosePlan: (value: string) => update('plan', value) };
}

function PurchaseAvailability({ plan, interval = 'monthly', venue = '' }: { plan?: MembershipPlan; interval?: BillingInterval; venue?: string }) {
  if (plan?.availability.checkoutEnabled) return <p className="member-availability">
    <Link className="button" to={checkoutPath(plan.slug, interval, venue)}>Review demo checkout</Link>
  </p>;
  return <p className="member-availability">
    {plan?.availability.acceptsNewPurchases === false
      ? 'This published plan is unavailable for new purchases.'
      : 'Membership purchasing is not available yet.'}
  </p>;
}

function Notice({ title, message, retry }: { title: string; message: string; retry?: () => void }) {
  return <section className="member-notice">
    <h2>{title}</h2>
    <p role={retry ? 'alert' : undefined}>{message}</p>
    {retry && <button type="button" className="button button--ghost" onClick={() => {
      document.getElementById('main')?.focus({ preventScroll: true }); retry();
    }}>Try again</button>}
  </section>;
}

function Comparison({ plans, interval, venue }: { plans: readonly MembershipPlan[]; interval: BillingInterval; venue: string }) {
  const groups = groupBenefits(plans);
  return <section className="member-comparison" id="membership-comparison" aria-labelledby="member-comparison-title" tabIndex={-1}>
    <div className="member-section-heading"><h2 id="member-comparison-title">Compare memberships</h2>
      <p>Compare published prices, venue scope and benefit status.</p></div>
    <p className="member-table-hint">Scroll the table to compare every plan.</p>
    <div className="member-table-scroll" role="region" aria-label="Membership comparison table" tabIndex={0}>
      <table>
        <caption className="sr-only">Published prices and benefits by plan</caption>
        <thead><tr><th scope="col">Plan</th>{plans.map((plan) => <th scope="col" key={plan.slug}>
          <Link to={membershipUrl(plan.slug, interval, venue)}>{plan.name}</Link>
          {plan.isSynthetic && <span className="member-table-demo">Provisional demo</span>}
        </th>)}</tr></thead>
        <tbody>
          <tr><th scope="row">Monthly price</th>{plans.map((plan) => <td key={plan.slug}><MembershipPrice plan={plan} interval="monthly" /></td>)}</tr>
          <tr><th scope="row">Annual price</th>{plans.map((plan) => <td key={plan.slug}><MembershipPrice plan={plan} interval="annual" /></td>)}</tr>
          <tr><th scope="row">Annual savings</th>{plans.map((plan) => <td key={plan.slug}>{annualSavings(plan) ? <Savings plan={plan} /> : '—'}</td>)}</tr>
          <tr><th scope="row">Venue scope</th>{plans.map((plan) => <td key={plan.slug}>{venueLabel(plan)}</td>)}</tr>
          {[...groups].map(([kind, group]) => <tr key={kind}>
            <th scope="row">{group.name}</th>
            {plans.map((plan) => {
              const benefit = plan.benefits.find((item) => item.kind === kind);
              return <td key={plan.slug}>{benefit ? <BenefitStatus benefit={benefit} /> : 'Unlisted'}</td>;
            })}
          </tr>)}
        </tbody>
      </table>
    </div>
  </section>;
}

function MembershipFaq({ plans }: { plans: readonly MembershipPlan[] }) {
  const questions = [
    ['Which plans can I explore?', plans.map((plan) => plan.name).join(', ') + '. The comparison uses the current published versions.'],
    ['What do the monthly and annual prices show?', 'The monthly amount covers one month. The annual amount is the total for one year. Demonstration prices include all applicable taxes, including GST.'],
    ['How can I tell which benefits are planned?', 'Each benefit carries its published status. Planned benefits await implementation, and description-only entries explain the catalogue without granting access.'],
    ['Where would the plan apply?', 'Each plan lists its venue scope. Use the comparison to see whether a plan applies at a specific venue or across published venues.'],
    ['Can I purchase a membership now?', plans.some((plan) => plan.availability.checkoutEnabled)
      ? 'Eligible plans offer local demonstration checkout. No money moves.'
      : 'Membership purchasing is not available yet. You can explore the published plans and compare their terms.'],
    ['How will the digital athlete pass work?', 'A future athlete pass will reflect a verified, active membership. Pass issuance and verification are planned.'],
  ];
  return <section className="member-faq" aria-labelledby="member-faq-title">
    <h2 id="member-faq-title">Membership questions</h2>
    <div>{questions.map(([question, answer]) => <details key={question}>
      <summary>{question}<Icon name="chevron" size={15} /></summary><p>{answer}</p>
    </details>)}</div>
  </section>;
}

function MembershipIndex() {
  const { interval, venue, selected, hash, chooseInterval, choosePlan } = useMembershipLocation();
  const { result, retry } = useRequest(venue, getMembershipPlans);
  const plans = result.state === 'ready' ? result.value : undefined;
  const selection = plans?.find((plan) => plan.slug === selected);
  const hasPlans = Boolean(plans?.length);
  useEffect(() => { document.title = 'Memberships | SportSync'; }, []);
  useEffect(() => {
    if (!hasPlans || hash !== '#membership-comparison') return;
    const comparison = document.getElementById('membership-comparison');
    comparison?.scrollIntoView();
    comparison?.focus({ preventScroll: true });
  }, [hasPlans, hash]);
  return <div className="wrap members-page">
    <header className="member-hero">
      <TrackGeometry />
      <div>
        <p className="eyebrow">SportSync memberships</p>
        <h1>Unlock your <em>next level.</em></h1>
        <p>Explore published plans, compare venue access and see which benefits are planned.</p>
      </div>
      <a className="member-hero-link" href="#membership-comparison" hidden={!hasPlans}>
        Compare memberships <Icon name="diagonal" />
      </a>
    </header>
    <section className="member-arena" id="membership-plans" aria-labelledby="member-arena-title">
      <div className="member-section-heading member-arena-heading">
        <div><h2 id="member-arena-title">Membership Arena</h2>
          <p className="member-demo-caption" hidden={!plans?.some((plan) => plan.isSynthetic)}>Provisional demo prices</p></div>
        <BillingToggle interval={interval} change={chooseInterval} />
      </div>
      {result.state === 'loading' && <p className="member-availability" hidden>Membership purchasing is not available yet.</p>}
      {result.state === 'loading' && <div className="member-skeleton" role="status">Loading membership plans…</div>}
      {result.state === 'error' && <Notice title="Membership catalogue unavailable" message={result.message} retry={retry} />}
      {plans === null && <Notice title="Venue unavailable" message="The requested venue is unavailable." />}
      {plans?.length === 0 && <Notice title="No published memberships" message="Membership plans will appear here when published." />}
      {plans && plans.length > 0 && <>
        {!plans.some((plan) => plan.availability.checkoutEnabled) && <PurchaseAvailability />}
        <div className="member-spread">
          {plans.map((plan, index) => <MembershipCard key={plan.slug} plan={plan} interval={interval} venue={venue}
            index={index} selected={selection?.slug === plan.slug} select={() => choosePlan(selection?.slug === plan.slug ? '' : plan.slug)} />)}
        </div>
        <p className="sr-only" aria-live="polite">{selection ? selection.name + ' selected for review.' : ''}</p>
        {selection && <section className="member-selection" aria-labelledby="member-selection-title">
          <div><h3 id="member-selection-title">Selected plan</h3><p>{selection.name} · {venueLabel(selection)}</p>
            <PurchaseAvailability plan={selection} interval={interval} venue={venue} /></div>
          <div>{selection.isSynthetic && <p className="member-muted">Provisional demo price</p>}
            <MembershipPrice plan={selection} interval={interval} />
            <Link className="member-inline-link" to={membershipUrl(selection.slug, interval, venue)}>View {selection.name} details <Icon name="diagonal" size={15} /></Link>
          </div>
        </section>}
      </>}
    </section>
    {plans && plans.length > 0 && <>
      <Comparison plans={plans} interval={interval} venue={venue} />
      <MembershipJourney plans={plans} />
      <MembershipFaq plans={plans} />
    </>}
  </div>;
}

function MembershipDetail({ slug }: { slug: string }) {
  const { venue, interval, chooseInterval } = useMembershipLocation();
  const { result, retry } = useRequest(JSON.stringify([slug, venue]), getMembershipDetail);
  const plan = result.state === 'ready' ? result.value : undefined;
  useEffect(() => { document.title = plan ? plan.name + ' Membership | SportSync' : 'Membership Details | SportSync'; }, [plan]);
  return <div className="wrap members-page member-detail-page">
    <Link className="member-inline-link" to={membershipUrl(null, interval, venue)}>All memberships</Link>
    {result.state === 'loading' && <div className="member-skeleton" role="status">Loading membership details…</div>}
    {result.state === 'error' && <><h1>Membership details</h1><Notice title="Plan details unavailable" message={result.message} retry={retry} /></>}
    {plan === null && <><h1>Membership unavailable</h1><p>This plan is unavailable in the published catalogue.</p></>}
    {plan && <>
      <header className="member-detail-heading">
        <p className="eyebrow">{plan.tier === plan.slug ? 'SportSync membership' : plan.tier + ' membership'}</p>
        <h1><span>{plan.name}</span>{' '}membership</h1>
        <p>{plan.description}</p>
      </header>
      <div className="member-detail-grid">
        <div>
          <BillingToggle interval={interval} change={chooseInterval} />
          <MembershipCard plan={plan} interval={interval} />
        </div>
        <section className="member-detail-terms" aria-labelledby="member-terms-title">
          <h2 id="member-terms-title">Published plan benefits</h2>
          <BenefitList benefits={plan.benefits} />
          <PurchaseAvailability plan={plan} interval={interval} venue={venue} />
          <Link className="button button--ghost" to={membershipUrl(null, interval, venue) + '#membership-comparison'}>
            Compare memberships <Icon name="diagonal" />
          </Link>
        </section>
      </div>
    </>}
  </div>;
}

export default function Memberships() {
  const { slug } = useParams();
  return slug ? <MembershipDetail slug={slug} /> : <MembershipIndex />;
}
