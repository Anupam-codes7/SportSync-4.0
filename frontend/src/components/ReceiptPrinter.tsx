import './receipt-printer.css';

export function ReceiptPrinter() {
  return <div className="receipt-printer" aria-hidden="true">
    <span className="receipt-light" />
    <svg viewBox="0 0 360 76" preserveAspectRatio="xMaxYMid slice">
      <path d="M130 94 209 15Q225 0 262 0h95M162 94l79-79Q257 0 294 0h77M194 94l79-79Q289 0 326 0h60" />
    </svg>
  </div>;
}
