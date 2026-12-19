import { priceFor, type BillingInterval, type MembershipPlan } from './data';
import './pricing.css';

export const taxDisclosure = 'Inclusive of all applicable taxes (including GST)';
const rupees = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0, minimumFractionDigits: 0 });

export function formatPaise(paise: bigint) {
  const fraction = paise % 100n;
  return rupees.format(paise / 100n) + (fraction ? '.' + String(fraction).padStart(2, '0') : '');
}

export function MembershipPrice({ plan, interval }: { plan: MembershipPlan; interval: BillingInterval }) {
  const price = priceFor(plan, interval);
  if (!price) return <p className="member-price-unavailable">
    {plan.isSynthetic ? `${interval === 'annual' ? 'Annual' : 'Monthly'} pricing unavailable.` : 'Pricing awaits confirmed tax treatment.'}
  </p>;
  return <div className="member-price" data-billing={interval}>
    <div className="member-price-line" key={interval}>
      <strong>{formatPaise(BigInt(price.amountMinor))}</strong><span>/{interval === 'annual' ? 'year' : 'month'}</span>
    </div>
    <p className="member-tax">{taxDisclosure}</p>
  </div>;
}

export function annualSavings(plan: MembershipPlan) {
  const monthly = priceFor(plan, 'monthly');
  const annual = priceFor(plan, 'annual');
  if (!monthly || !annual) return;
  const baseline = 12n * BigInt(monthly.amountMinor);
  const difference = baseline - BigInt(annual.amountMinor);
  if (difference <= 0n) return;
  const tenths = (difference * 1000n + baseline / 2n) / baseline;
  return { total: formatPaise(difference), percent: `${tenths / 10n}.${tenths % 10n}%` };
}

export function Savings({ plan }: { plan: MembershipPlan }) {
  const savings = annualSavings(plan);
  return savings ? <p className="member-savings">Save {savings.total} ({savings.percent}) versus 12 monthly payments</p> : null;
}

export function BillingToggle({ interval, change }: { interval: BillingInterval; change: (value: BillingInterval) => void }) {
  return <fieldset className="member-billing">
    <legend className="sr-only">Billing interval</legend>
    <div className="member-billing-track" data-interval={interval}>
      {(['monthly', 'annual'] as const).map((choice) => <label key={choice}>
        <input className="sr-only" type="radio" name="membership-billing" value={choice}
          checked={interval === choice} onChange={() => change(choice)} />
        <span>{choice === 'annual' ? 'Annual' : 'Monthly'}</span>
      </label>)}
    </div>
    <p className="sr-only" role="status">{interval === 'annual' ? 'Annual billing. Amounts are yearly totals.' : 'Monthly billing.'}</p>
  </fieldset>;
}
