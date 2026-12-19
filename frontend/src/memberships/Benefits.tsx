import type { Benefit, MembershipPlan } from './data';

export function benefitStatus(status: string) {
  if (status === 'enforceable') return 'Available';
  if (status === 'planned') return 'Planned';
  if (status === 'descriptive') return 'Description only';
  return 'Status unconfirmed';
}

function discountText(basisPoints: number) {
  const fraction = basisPoints % 100;
  return Math.floor(basisPoints / 100) + (fraction ? '.' + String(fraction).padStart(2, '0').replace(/0$/, '') : '') + '%';
}

export function BenefitStatus({ benefit }: { benefit: Benefit }) {
  return <span className="member-benefit-status" data-status={benefit.status}>
    {benefit.discountBps !== null ? discountText(benefit.discountBps) + ' · ' : ''}{benefitStatus(benefit.status)}
  </span>;
}

export function BenefitList({ benefits }: { benefits: readonly Benefit[] }) {
  return benefits.length ? <ul className="member-benefit-list">
    {benefits.map((benefit) => <li key={benefit.kind}>
      <div><strong>{benefit.name}</strong><BenefitStatus benefit={benefit} /></div>
      <p>{benefit.description}</p>
    </li>)}
  </ul> : <p className="member-muted">No benefits are listed for this plan.</p>;
}

export function groupBenefits(plans: readonly MembershipPlan[]) {
  const groups = new Map<string, { name: string; variants: { benefit: Benefit; plans: string[] }[] }>();
  for (const plan of plans) {
    for (const benefit of plan.benefits) {
      const grouped = groups.get(benefit.kind) ?? { name: benefit.name, variants: [] };
      const match = grouped.variants.find((entry) => entry.benefit.status === benefit.status &&
        entry.benefit.discountBps === benefit.discountBps && entry.benefit.description === benefit.description);
      if (match) match.plans.push(plan.name);
      else grouped.variants.push({ benefit, plans: [plan.name] });
      groups.set(benefit.kind, grouped);
    }
  }
  return groups;
}
