import { useLocation, useMatch } from 'react-router-dom';
import { Checkout, CustomerOrders, OrderRoute } from './Customer';
import { DocumentsRoute } from './FinancialDocuments';
import { AdjustmentRoute, ReconciliationRoute, RefundRoute } from './Refunds';
import { LeadRoute, ReviewRoute, StaffWorkspace } from './Staff';
import './commerce.css';

export default function CommerceRoutes() {
  const { pathname } = useLocation();
  const staff = pathname.startsWith('/commerce');
  const checkout = useMatch('/memberships/:slug/checkout');
  const lead = useMatch('/commerce/leads/:reference');
  const review = useMatch('/commerce/payments/:reference');
  const refund = useMatch('/commerce/refunds/:reference');
  const reconciliation = useMatch('/commerce/reconciliations/:reference');
  const adjustment = useMatch((staff ? '/commerce' : '/account') + '/orders/:reference/adjustments/:adjustment');
  const order = useMatch({ path: staff ? '/commerce/orders/:reference' : '/account/orders/:reference', end: false });
  if (checkout) return <Checkout />;
  if (lead) return <LeadRoute />;
  if (review) return <ReviewRoute />;
  if (refund) return <RefundRoute />;
  if (reconciliation) return <ReconciliationRoute />;
  if (adjustment) return <AdjustmentRoute staff={staff} />;
  if (order) return pathname.endsWith('/documents') ? <DocumentsRoute staff={staff} /> : <OrderRoute staff={staff} />;
  return staff ? <StaffWorkspace /> : <CustomerOrders />;
}
