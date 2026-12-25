import { useState } from "react";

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

/** Password input with a show/hide (eye) button. Accepts the same props as <input>. */
export function PasswordInput(props) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="password-input">
      <input {...props} type={visible ? "text" : "password"} />
      <button type="button" className="eye-btn" onClick={() => setVisible((v) => !v)}
        aria-label={visible ? "Hide password" : "Show password"} aria-pressed={visible} title={visible ? "Hide password" : "Show password"}>
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2"
          strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
          <circle cx="12" cy="12" r="3" />
          {!visible && <line x1="3" y1="3" x2="21" y2="21" />}  {/* crossed out = password hidden */}
        </svg>
      </button>
    </div>
  );
}

/** Nepali mobile number: digits only, 10 long, starting with 97 or 98. */
export const NEPAL_PHONE_HINT = "10 digits starting with 97 or 98, e.g. 9812345678";
export function PhoneInput({ onChange, ...props }) {
  return (
    <input {...props} type="tel" inputMode="numeric" maxLength={10} pattern="9[78][0-9]{8}"
      placeholder="98XXXXXXXX" title={NEPAL_PHONE_HINT}
      onChange={(e) => { e.target.value = e.target.value.replace(/\D/g, "").slice(0, 10); onChange?.(e); }} />
  );
}
