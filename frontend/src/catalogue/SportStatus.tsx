import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

export function SportLoading({ detail = false }: { detail?: boolean }) {
  if (detail) return (
    <div className="detail-pending">
      <div className="sport-detail-hero">
        <div className="wrap sport-detail-heading pending-heading">
          <p role="status">Loading sport…</p>
          <span className="skeleton skeleton-title" aria-hidden="true" />
          <span className="skeleton skeleton-line" aria-hidden="true" />
        </div>
        <div className="sport-detail-image skeleton-stage" aria-hidden="true" />
      </div>
      <div className="wrap pending-rail" aria-hidden="true">
        <span className="skeleton" /><span className="skeleton" /><span className="skeleton" />
      </div>
    </div>
  );

  return (
    <div className="catalogue-grid" aria-hidden="true">
      {[0, 1, 2].map((slot) => <div key={slot} className="pending-card">
        <div className="skeleton-stage" />
        <div className="pending-card-copy"><span className="skeleton skeleton-title" /><span className="skeleton skeleton-line" /></div>
      </div>)}
    </div>
  );
}

export function SportNotice({ title, message, level = 2, error = false, children }: {
  title: string; message: string; level?: 1 | 2; error?: boolean; children?: ReactNode;
}) {
  const Heading = level === 1 ? 'h1' : 'h2';
  return (
    <section className="catalogue-empty sport-notice">
      <div role={error ? 'alert' : undefined}>
        <Heading>{title}</Heading>
        <p>{message}</p>
      </div>
      <div className="sport-notice-actions">{children}</div>
    </section>
  );
}

export function SportRetry({ retry, focusId = 'main' }: { retry: () => void; focusId?: string }) {
  return <button className="button" type="button" onClick={() => {
    document.getElementById(focusId)?.focus({ preventScroll: true });
    retry();
  }}>Try again</button>;
}

export function BrowseSports() {
  return <Link className="button button--ghost" to="/sports">Browse sports</Link>;
}
