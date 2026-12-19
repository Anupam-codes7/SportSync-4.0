import { Link } from 'react-router-dom';
import { useRequest } from '../catalogue/useRequest';
import { getMembershipPreview, membershipUrl, venueLabel } from './data';
import { MembershipPrice } from './Pricing';

export default function MembershipPreview() {
  const { result, retry } = useRequest('', getMembershipPreview);
  if (result.state === 'loading') return <p className="membership-preview-status" role="status">Loading published plans…</p>;
  if (result.state === 'error') return <div className="membership-preview-status">
    <p role="alert">{result.message}</p>
    <button className="button button--ghost" type="button" onClick={retry}>Try membership preview again</button>
  </div>;
  if (!result.value.length) return <p className="membership-preview-status">No memberships are currently published.</p>;
  return <ul className="membership-preview-list">
    {result.value.map((plan) => <li key={plan.slug}>
      <h3><Link to={membershipUrl(plan.slug)}>{plan.name}</Link></h3>
      <MembershipPrice plan={plan} interval="monthly" />
      <p className="membership-preview-scope">{venueLabel(plan)}{plan.isSynthetic && ' · Provisional demo'}</p>
    </li>)}
  </ul>;
}
