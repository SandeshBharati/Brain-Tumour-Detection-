export function Loading({ label = "Loading…" }) {
  return <div className="state" role="status"><span className="spinner" aria-hidden="true" />{label}</div>;
}

export function ErrorMessage({ message }) {
  return message ? <div className="alert alert-error" role="alert">{message}</div> : null;
}

export function SuccessMessage({ message }) {
  return message ? <div className="alert alert-success" role="status">{message}</div> : null;
}

export function EmptyState({ children }) {
  return <div className="state muted">{children}</div>;
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="page-header">
      <div><h1>{title}</h1>{subtitle && <p className="muted">{subtitle}</p>}</div>
      {actions && <div className="actions">{actions}</div>}
    </div>
  );
}

export function Card({ title, actions, children }) {
  return (
    <section className="card">
      {(title || actions) && <div className="card-header"><h2>{title}</h2>{actions}</div>}
      {children}
    </section>
  );
}

export function StatCard({ label, value, tone = "primary" }) {
  return <div className={`stat stat-${tone}`}><span className="stat-value">{value ?? "—"}</span><span className="stat-label">{label}</span></div>;
}

const BADGE_TONES = {
  approved: "success", active: "success", final: "success", completed: "success",
  pending: "warning", draft: "warning",
  rejected: "danger", inactive: "danger",
};
export function Badge({ status, label }) {
  return <span className={`badge badge-${BADGE_TONES[status] || "neutral"}`}>{label || status}</span>;
}

export function Disclaimer({ text }) {
  return (
    <p className="disclaimer" role="note">
      {text || "AI predictions support clinical decisions only. They are not confirmed medical diagnoses; a qualified doctor must review every result."}
    </p>
  );
}
