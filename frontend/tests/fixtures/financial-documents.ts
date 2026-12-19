export const financialOrder = 'ORD-' + '1'.repeat(30);
export const issuedAt = '2026-12-13T15:30:00+05:30';
export const demoNotice = 'DEMONSTRATION DOCUMENT — NOT A STATUTORY TAX INVOICE';
export const disclosure = 'Inclusive of all applicable taxes (including GST)';

export const financialDocuments = {
  invoice: { reference: 'INV-' + '3'.repeat(30), issuedAt },
  receipt: { reference: 'RCP-' + '4'.repeat(30), issuedAt },
  snapshot: {
    synthetic: true, notice: demoNotice, taxDisclosure: disclosure, orderReference: financialOrder,
    paymentReference: 'PAY-' + '2'.repeat(30), subscriptionReference: 'SUB-' + '5'.repeat(31),
    customer: { name: 'Synthetic Athlete', email: 'athlete@example.test' },
    issuer: { name: 'SportSync demonstration' }, venue: { slug: 'demo-velocity-arena', name: 'Velocity Arena Demo' },
    plan: { slug: 'silver', name: 'Silver', version: 1 }, interval: 'annual', currency: 'INR',
    grossAmountMinor: 999900, totalPaidMinor: 999900, baseAmountMinor: 949900, taxAmountMinor: 50000,
    taxTreatment: 'taxable', taxComponents: [{ code: 'DEMO', label: 'Synthetic tax component', amountMinor: 50000 }],
    method: 'offline_upi', maskedExternalReference: '••••8X42', verifiedAt: issuedAt, receivedAt: issuedAt,
  },
};
