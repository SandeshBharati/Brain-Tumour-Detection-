import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import api, { ensureCsrf, errorMessage } from "../api/client";
import { HOME_BY_ROLE, useAuth } from "../auth/AuthContext";
import { ErrorMessage, NEPAL_PHONE_HINT, PasswordInput, PhoneInput, SuccessMessage } from "../components/ui";

function AuthShell({ title, subtitle, children, footer }) {
  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="brand brand-dark">NeuroScan<span>Brain Tumor Detection System</span></div>
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
        {children}
        {footer && <div className="auth-footer">{footer}</div>}
      </div>
    </div>
  );
}

function Field({ label, ...props }) {
  const input = props.type === "password" ? <PasswordInput {...props} /> : <input {...props} />;
  return <label className="field"><span>{label}</span>{input}</label>;
}

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={HOME_BY_ROLE[user.role]} replace />;

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      const u = await login(form.email, form.password);
      const from = location.state?.from;
      navigate(from && from.startsWith(HOME_BY_ROLE[u.role]) ? from : HOME_BY_ROLE[u.role], { replace: true });
    } catch (err) {
      setError(errorMessage(err, "Login failed."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Sign in" subtitle="Use your registered email and password."
      footer={<>New patient? <Link to="/register">Create an account</Link> · Doctor? <Link to="/register/doctor">Request access</Link></>}>
      <form onSubmit={submit} className="form">
        <Field label="Email" type="email" autoComplete="email" required value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <Field label="Password" type="password" autoComplete="current-password" required value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <ErrorMessage message={error} />
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
    </AuthShell>
  );
}

function useRegistration(url, initial) {
  const [form, setForm] = useState(initial);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const bind = (name) => ({ value: form[name], onChange: (e) => setForm({ ...form, [name]: e.target.value }) });

  async function submit(e) {
    e.preventDefault();
    if (form.password !== form.confirm) { setError("Passwords do not match."); return; }
    setBusy(true); setError("");
    const body = Object.fromEntries(Object.entries(form).filter(([k, v]) => k !== "confirm" && v !== ""));
    try {
      await ensureCsrf();
      await api.post(url, body);
      setDone(true);
    } catch (err) {
      setError(errorMessage(err, "Registration failed."));
    } finally {
      setBusy(false);
    }
  }
  return { bind, submit, error, done, busy };
}

const ACCOUNT = { username: "", email: "", full_name: "", password: "", confirm: "" };

function AccountFields({ bind }) {
  return (
    <>
      <Field label="Full name" required maxLength={100} {...bind("full_name")} />
      <div className="grid-2">
        <Field label="Username" required minLength={3} maxLength={50} pattern="[A-Za-z0-9_.\-]+"
          title="Letters, numbers, dot, dash or underscore" {...bind("username")} />
        <Field label="Email" type="email" required {...bind("email")} />
      </div>
      <div className="grid-2">
        <Field label="Password" type="password" required minLength={8} autoComplete="new-password" {...bind("password")} />
        <Field label="Confirm password" type="password" required minLength={8} autoComplete="new-password" {...bind("confirm")} />
      </div>
    </>
  );
}

export function RegisterPatientPage() {
  const r = useRegistration("/auth/register/patient", { ...ACCOUNT, date_of_birth: "", gender: "", phone: "" });
  if (r.done) {
    return <AuthShell title="Account created"><SuccessMessage message="Your patient account is ready." />
      <Link className="btn btn-primary btn-block" to="/login">Go to sign in</Link></AuthShell>;
  }
  return (
    <AuthShell title="Patient registration" footer={<>Already registered? <Link to="/login">Sign in</Link></>}>
      <form onSubmit={r.submit} className="form">
        <AccountFields bind={r.bind} />
        <div className="grid-2">
          <Field label="Date of birth" type="date" required max={new Date().toISOString().slice(0, 10)} {...r.bind("date_of_birth")} />
          <label className="field"><span>Gender</span>
            <select required {...r.bind("gender")}>
              <option value="">Select…</option><option value="female">Female</option>
              <option value="male">Male</option><option value="other">Other</option>
            </select>
          </label>
        </div>
        <label className="field"><span>Mobile number (optional)</span><PhoneInput {...r.bind("phone")} />
          <small className="muted">{NEPAL_PHONE_HINT}</small></label>
        <ErrorMessage message={r.error} />
        <button className="btn btn-primary btn-block" disabled={r.busy}>{r.busy ? "Creating account…" : "Create account"}</button>
      </form>
    </AuthShell>
  );
}

export function RegisterDoctorPage() {
  const r = useRegistration("/auth/register/doctor", { ...ACCOUNT, license_number: "", specialization: "", phone: "" });
  if (r.done) {
    return <AuthShell title="Request submitted">
      <SuccessMessage message="Your doctor account was created and is awaiting administrator approval. You can sign in once it is approved." />
      <Link className="btn btn-outline btn-block" to="/login">Back to sign in</Link></AuthShell>;
  }
  return (
    <AuthShell title="Doctor account request" subtitle="An administrator verifies every doctor before activation."
      footer={<>Already approved? <Link to="/login">Sign in</Link></>}>
      <form onSubmit={r.submit} className="form">
        <AccountFields bind={r.bind} />
        <div className="grid-2">
          <Field label="Medical license number" required minLength={3} maxLength={50} {...r.bind("license_number")} />
          <Field label="Specialization (optional)" maxLength={100} {...r.bind("specialization")} />
        </div>
        <label className="field"><span>Mobile number (optional)</span><PhoneInput {...r.bind("phone")} /></label>
        <ErrorMessage message={r.error} />
        <button className="btn btn-primary btn-block" disabled={r.busy}>{r.busy ? "Submitting…" : "Submit request"}</button>
      </form>
    </AuthShell>
  );
}
