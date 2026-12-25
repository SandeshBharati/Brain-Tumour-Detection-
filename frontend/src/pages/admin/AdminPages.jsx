import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import api, { errorMessage } from "../../api/client";
import { Badge, Card, EmptyState, ErrorMessage, Loading, PageHeader, PasswordInput, PhoneInput, StatCard, SuccessMessage } from "../../components/ui";
import { fmtDate } from "../../format";
import { useApi } from "../../useApi";
import { AuditTable } from "../SharedPages";

export function AdminDashboard() {
  const stats = useApi("/admin/stats");
  if (stats.loading) return <Loading />;
  if (stats.error) return <ErrorMessage message={stats.error} />;
  const s = stats.data;
  return (
    <>
      <PageHeader title="Administration" subtitle="System overview" />
      <div className="stats">
        <StatCard label="Registered doctors" value={s.doctors_total} />
        <StatCard label="Active doctors" value={s.doctors_active} tone="success" />
        <StatCard label="Pending approval" value={s.doctors_pending} tone="warning" />
        <StatCard label="Inactive doctors" value={s.doctors_inactive} tone="danger" />
        <StatCard label="Registered patients" value={s.patients_total} tone="accent" />
        <StatCard label="MRI predictions" value={s.predictions_total} tone="accent" />
      </div>
      {s.doctors_pending > 0 && (
        <div className="alert alert-warning">{s.doctors_pending} doctor account(s) awaiting verification. <Link to="/admin/doctors">Review now</Link></div>
      )}
      <Card title="Recent system activity" actions={<Link to="/admin/activity">View all</Link>}>
        <AuditTable logs={s.recent_activity} showUser />
      </Card>
    </>
  );
}

const FILTERS = [["", "All"], ["pending", "Pending"], ["approved", "Approved"], ["rejected", "Rejected"]];

export function AdminDoctors() {
  const [filter, setFilter] = useState("");
  const doctors = useApi("/admin/doctors", filter ? { verification_status: filter } : undefined);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);

  async function act(url, confirmText) {
    if (confirmText && !window.confirm(confirmText)) return;
    setError("");
    try { await api.post(url); doctors.reload(); } catch (err) { setError(errorMessage(err)); }
  }

  return (
    <>
      <PageHeader title="Doctors" subtitle="Verify, activate and manage doctor accounts."
        actions={<button className="btn btn-primary" onClick={() => setShowCreate(!showCreate)}>{showCreate ? "Close" : "Add doctor"}</button>} />
      {showCreate && <CreateDoctorForm onCreated={() => { setShowCreate(false); doctors.reload(); }} />}
      <div className="tabs" role="tablist">
        {FILTERS.map(([value, label]) => (
          <button key={value} role="tab" aria-selected={filter === value} className={filter === value ? "active" : ""} onClick={() => setFilter(value)}>{label}</button>
        ))}
      </div>
      <ErrorMessage message={error} />
      <Card>
        {doctors.loading ? <Loading /> : <ErrorMessage message={doctors.error} />}
        {doctors.data && (doctors.data.length === 0 ? <EmptyState>No doctors in this list.</EmptyState> : (
          <div className="table-wrap"><table>
            <thead><tr><th>Name</th><th>Email</th><th>License</th><th>Specialization</th><th>Verification</th><th>Account</th><th>Actions</th></tr></thead>
            <tbody>{doctors.data.map((d) => (
              <tr key={d.id}>
                <td>{d.full_name}</td><td>{d.email}</td><td>{d.license_number}</td><td>{d.specialization || "—"}</td>
                <td><Badge status={d.verification_status} /></td>
                <td><Badge status={d.is_active ? "active" : "inactive"} /></td>
                <td className="row-actions">
                  {d.verification_status !== "approved" && <button className="btn btn-sm btn-primary" onClick={() => act(`/admin/doctors/${d.id}/approve`)}>Approve</button>}
                  {d.verification_status !== "rejected" && <button className="btn btn-sm btn-outline" onClick={() => act(`/admin/doctors/${d.id}/reject`, `Reject ${d.full_name}? They will lose access.`)}>Reject</button>}
                  {d.is_active
                    ? <button className="btn btn-sm btn-danger" onClick={() => act(`/admin/users/${d.user_id}/deactivate`, `Deactivate ${d.full_name}? They will be signed out.`)}>Deactivate</button>
                    : <button className="btn btn-sm btn-outline" onClick={() => act(`/admin/users/${d.user_id}/activate`)}>Activate</button>}
                </td>
              </tr>))}
            </tbody>
          </table></div>
        ))}
      </Card>
    </>
  );
}

function CreateDoctorForm({ onCreated }) {
  const [form, setForm] = useState({ full_name: "", username: "", email: "", password: "", license_number: "", specialization: "" });
  const [error, setError] = useState("");
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });
  async function submit(e) {
    e.preventDefault(); setError("");
    const body = Object.fromEntries(Object.entries(form).filter(([, v]) => v !== ""));
    try { await api.post("/admin/doctors", body); onCreated(); } catch (err) { setError(errorMessage(err)); }
  }
  return (
    <Card title="Add an approved doctor">
      <form className="form" onSubmit={submit}>
        <div className="grid-3">
          <label className="field"><span>Full name</span><input required {...bind("full_name")} /></label>
          <label className="field"><span>Username</span><input required minLength={3} pattern="[A-Za-z0-9_.\-]+" {...bind("username")} /></label>
          <label className="field"><span>Email</span><input type="email" required {...bind("email")} /></label>
          <label className="field"><span>Temporary password</span><PasswordInput required minLength={8} autoComplete="new-password" {...bind("password")} /></label>
          <label className="field"><span>License number</span><input required minLength={3} {...bind("license_number")} /></label>
          <label className="field"><span>Specialization</span><input {...bind("specialization")} /></label>
        </div>
        <ErrorMessage message={error} />
        <button className="btn btn-primary">Create doctor</button>
      </form>
    </Card>
  );
}

export function AdminPatients() {
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const patients = useApi("/patients", { q: search || undefined, limit: 100 });
  const [showCreate, setShowCreate] = useState(false);
  return (
    <>
      <PageHeader title="Patients" subtitle="All registered patients."
        actions={<button className="btn btn-primary" onClick={() => setShowCreate(!showCreate)}>{showCreate ? "Close" : "Add patient record"}</button>} />
      {showCreate && <CreatePatientForm onCreated={() => { setShowCreate(false); patients.reload(); }} />}
      <form className="search" onSubmit={(e) => { e.preventDefault(); setSearch(q); }}>
        <input type="search" placeholder="Search by name, code or email" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search patients" />
        <button className="btn btn-outline">Search</button>
      </form>
      <Card>
        {patients.loading ? <Loading /> : <ErrorMessage message={patients.error} />}
        {patients.data && <PatientTable patients={patients.data} base="/admin" />}
      </Card>
    </>
  );
}

export function PatientTable({ patients, base }) {
  if (!patients.length) return <EmptyState>No patients found.</EmptyState>;
  return (
    <div className="table-wrap"><table>
      <thead><tr><th>Name</th><th>Code</th><th>Gender</th><th>Date of birth</th><th>Contact</th><th /></tr></thead>
      <tbody>{patients.map((p) => (
        <tr key={p.id}>
          <td>{p.name}</td><td>{p.patient_code || "—"}</td><td className="cap">{p.gender}</td>
          <td>{p.date_of_birth}</td><td className="muted small">{p.email || p.phone || "—"}</td>
          <td><Link to={`${base}/patients/${p.id}`}>Open</Link></td>
        </tr>))}
      </tbody>
    </table></div>
  );
}

function CreatePatientForm({ onCreated }) {
  const [form, setForm] = useState({ name: "", date_of_birth: "", gender: "", patient_code: "", phone: "", email: "", notes: "" });
  const [error, setError] = useState("");
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });
  async function submit(e) {
    e.preventDefault(); setError("");
    const body = Object.fromEntries(Object.entries(form).filter(([, v]) => v !== ""));
    try { await api.post("/admin/patients", body); onCreated(); } catch (err) { setError(errorMessage(err)); }
  }
  return (
    <Card title="Add a patient record (without login account)">
      <form className="form" onSubmit={submit}>
        <div className="grid-3">
          <label className="field"><span>Name</span><input required {...bind("name")} /></label>
          <label className="field"><span>Date of birth</span><input type="date" required {...bind("date_of_birth")} /></label>
          <label className="field"><span>Gender</span><select required {...bind("gender")}><option value="">Select…</option><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option></select></label>
          <label className="field"><span>Patient code</span><input maxLength={20} {...bind("patient_code")} /></label>
          <label className="field"><span>Mobile number</span><PhoneInput {...bind("phone")} /></label>
          <label className="field"><span>Email</span><input type="email" {...bind("email")} /></label>
        </div>
        <label className="field"><span>Notes</span><textarea rows={2} {...bind("notes")} /></label>
        <ErrorMessage message={error} />
        <button className="btn btn-primary">Create patient</button>
      </form>
    </Card>
  );
}

export function AdminAssignments() {
  const assignments = useApi("/admin/assignments");
  const doctors = useApi("/admin/doctors", { verification_status: "approved" });
  const patients = useApi("/patients", { limit: 100 });
  const [form, setForm] = useState({ doctor_id: "", patient_id: "" });
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const doctorName = useMemo(() => Object.fromEntries((doctors.data || []).map((d) => [d.id, d.full_name])), [doctors.data]);
  const patientName = useMemo(() => Object.fromEntries((patients.data || []).map((p) => [p.id, p.name])), [patients.data]);

  async function assign(e) {
    e.preventDefault(); setError(""); setMessage("");
    try {
      await api.post("/admin/assignments", { doctor_id: Number(form.doctor_id), patient_id: Number(form.patient_id) });
      setMessage("Patient assigned."); assignments.reload();
    } catch (err) { setError(errorMessage(err)); }
  }
  async function remove(a) {
    if (!window.confirm(`Remove ${patientName[a.patient_id] || "this patient"} from ${doctorName[a.doctor_id] || "this doctor"}? The doctor loses access; reports are kept.`)) return;
    setError(""); setMessage("");
    try { await api.delete(`/admin/assignments/${a.id}`); assignments.reload(); } catch (err) { setError(errorMessage(err)); }
  }

  const loading = assignments.loading || doctors.loading || patients.loading;
  return (
    <>
      <PageHeader title="Doctor–patient assignments" subtitle="Doctors can only see patients assigned to them." />
      <Card title="Assign a patient">
        <form className="form inline-form" onSubmit={assign}>
          <label className="field"><span>Doctor (approved, active)</span>
            <select required value={form.doctor_id} onChange={(e) => setForm({ ...form, doctor_id: e.target.value })}>
              <option value="">Select doctor…</option>
              {(doctors.data || []).filter((d) => d.is_active).map((d) => <option key={d.id} value={d.id}>{d.full_name} ({d.specialization || "General"})</option>)}
            </select></label>
          <label className="field"><span>Patient</span>
            <select required value={form.patient_id} onChange={(e) => setForm({ ...form, patient_id: e.target.value })}>
              <option value="">Select patient…</option>
              {(patients.data || []).map((p) => <option key={p.id} value={p.id}>{p.name}{p.patient_code ? ` (${p.patient_code})` : ""}</option>)}
            </select></label>
          <button className="btn btn-primary">Assign</button>
        </form>
        <ErrorMessage message={error} /><SuccessMessage message={message} />
      </Card>
      <Card title="Current assignments">
        {loading ? <Loading /> : <ErrorMessage message={assignments.error || doctors.error || patients.error} />}
        {!loading && assignments.data && (assignments.data.length === 0 ? <EmptyState>No assignments yet.</EmptyState> : (
          <div className="table-wrap"><table>
            <thead><tr><th>Doctor</th><th>Patient</th><th>Assigned</th><th /></tr></thead>
            <tbody>{assignments.data.map((a) => (
              <tr key={a.id}>
                <td>{doctorName[a.doctor_id] || `Doctor #${a.doctor_id}`}</td>
                <td><Link to={`/admin/patients/${a.patient_id}`}>{patientName[a.patient_id] || `Patient #${a.patient_id}`}</Link></td>
                <td>{fmtDate(a.assigned_at)}</td>
                <td><button className="btn btn-sm btn-outline" onClick={() => remove(a)}>Remove</button></td>
              </tr>))}
            </tbody>
          </table></div>
        ))}
      </Card>
    </>
  );
}

export function AdminActivity() {
  const [action, setAction] = useState("");
  const logs = useApi("/admin/audit-logs", { action: action || undefined, limit: 200 });
  return (
    <>
      <PageHeader title="Activity log" subtitle="Important actions across the system." />
      <div className="search">
        <select value={action} onChange={(e) => setAction(e.target.value)} aria-label="Filter by action">
          <option value="">All actions</option>
          {["login", "login_failed", "login_blocked", "logout", "register_patient", "register_doctor", "doctor_approved", "doctor_rejected",
            "activate_user", "deactivate_user", "assign_patient", "unassign_patient", "create_prediction", "create_report", "update_report",
            "refresh_token_reuse"].map((a) => <option key={a} value={a}>{a.replaceAll("_", " ")}</option>)}
        </select>
      </div>
      <Card>{logs.loading ? <Loading /> : <ErrorMessage message={logs.error} />}{logs.data && <AuditTable logs={logs.data} showUser />}</Card>
    </>
  );
}
