import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import api, { errorMessage } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { DownloadPdfButton, MriImage, PredictionTable, ProbabilityBars, ReportView, ResultSummary, UploadForm } from "../components/Medical";
import { Badge, Card, Disclaimer, EmptyState, ErrorMessage, Loading, PageHeader, PhoneInput, SuccessMessage } from "../components/ui";
import { ageFrom, fmtDate, fmtDay } from "../format";
import { useApi } from "../useApi";

const BASE = { admin: "/admin", doctor: "/doctor", patient: "/patient" };
export const predictionPath = (role, id) => (role === "patient" ? `/patient/scans/${id}` : `${BASE[role]}/predictions/${id}`);

/** Patient profile with scans and reports. Admin can edit details; doctors can upload MRIs. */
export function PatientDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const patient = useApi(`/patients/${id}`);
  const predictions = useApi(`/patients/${id}/predictions`);
  const reports = useApi("/reports", { patient_id: id });
  const [editing, setEditing] = useState(false);

  if (patient.loading) return <Loading />;
  if (patient.error) return <ErrorMessage message={patient.error} />;
  const p = patient.data;

  return (
    <>
      <PageHeader title={p.name} subtitle={`Patient #${p.id}${p.patient_code ? ` · ${p.patient_code}` : ""}`}
        actions={user.role === "admin" && <button className="btn btn-outline" onClick={() => setEditing(!editing)}>{editing ? "Close editor" : "Edit details"}</button>} />
      {editing ? <PatientEditForm patient={p} onSaved={(data) => { patient.setData(data); setEditing(false); }} /> : (
        <Card title="Profile">
          <dl className="details">
            <dt>Age</dt><dd>{ageFrom(p.date_of_birth)} ({fmtDay(p.date_of_birth)})</dd>
            <dt>Gender</dt><dd className="cap">{p.gender}</dd>
            <dt>Phone</dt><dd>{p.phone || "—"}</dd>
            <dt>Email</dt><dd>{p.email || "—"}</dd>
            <dt>Account</dt><dd>{p.user_id ? "Registered patient" : "Record without login"}</dd>
            {p.notes && <><dt>Notes</dt><dd className="pre">{p.notes}</dd></>}
          </dl>
        </Card>
      )}
      {user.role === "doctor" && (
        <Card title="Upload MRI for this patient">
          <UploadForm patientId={p.id} onUploaded={() => predictions.reload()} />
          <Disclaimer />
        </Card>
      )}
      <Card title="MRI scans and AI predictions">
        {predictions.loading ? <Loading /> : <ErrorMessage message={predictions.error} />}
        {predictions.data && <PredictionTable predictions={predictions.data} linkTo={(x) => predictionPath(user.role, x.id)} />}
      </Card>
      <Card title="Medical reports">
        {reports.loading ? <Loading /> : <ErrorMessage message={reports.error} />}
        {reports.data && <ReportList reports={reports.data} role={user.role} />}
      </Card>
    </>
  );
}

function PatientEditForm({ patient, onSaved }) {
  const [form, setForm] = useState({ name: patient.name, date_of_birth: patient.date_of_birth, gender: patient.gender,
    patient_code: patient.patient_code || "", phone: patient.phone || "", email: patient.email || "", notes: patient.notes || "" });
  const [error, setError] = useState("");
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });
  async function save(e) {
    e.preventDefault(); setError("");
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v === "" ? null : v]));
    try { onSaved((await api.patch(`/admin/patients/${patient.id}`, body)).data); }
    catch (err) { setError(errorMessage(err)); }
  }
  return (
    <Card title="Edit patient details">
      <form className="form" onSubmit={save}>
        <div className="grid-2">
          <label className="field"><span>Name</span><input required {...bind("name")} /></label>
          <label className="field"><span>Patient code</span><input maxLength={20} {...bind("patient_code")} /></label>
          <label className="field"><span>Date of birth</span><input type="date" required {...bind("date_of_birth")} /></label>
          <label className="field"><span>Gender</span><select {...bind("gender")}><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option></select></label>
          <label className="field"><span>Mobile number</span><PhoneInput {...bind("phone")} /></label>
          <label className="field"><span>Email</span><input type="email" {...bind("email")} /></label>
        </div>
        <label className="field"><span>Notes</span><textarea rows={3} {...bind("notes")} /></label>
        <ErrorMessage message={error} />
        <button className="btn btn-primary">Save changes</button>
      </form>
    </Card>
  );
}

export function ReportList({ reports, role }) {
  if (!reports.length) return <EmptyState>{role === "patient" ? "No completed reports yet." : "No reports yet."}</EmptyState>;
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Updated</th><th>Doctor</th><th>Status</th><th>Summary</th><th /></tr></thead>
        <tbody>
          {reports.map((r) => (
            <tr key={r.id}>
              <td>{fmtDate(r.updated_at)}</td>
              <td>{r.doctor_name}</td>
              <td><Badge status={r.status} label={r.status === "final" ? "Final" : "Draft"} /></td>
              <td className="truncate">{r.diagnosis_notes || r.observations || "—"}</td>
              <td>
                <div className="actions">
                  <Link to={predictionPath(role, r.prediction_id)}>Open</Link>
                  {role === "patient" && r.status === "final" && <DownloadPdfButton reportId={r.id} className="btn btn-outline btn-sm" />}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** One MRI prediction with its image, probabilities and medical report. */
export function PredictionDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const prediction = useApi(`/predictions/${id}`);
  const [report, setReport] = useState(undefined); // undefined = loading, null = none
  const [reportError, setReportError] = useState("");

  useEffect(() => {
    if (!prediction.data) return;
    api.get("/reports", { params: { patient_id: prediction.data.patient_id, limit: 100 } })
      .then(({ data }) => setReport(data.find((r) => r.prediction_id === prediction.data.id) || null))
      .catch((err) => { setReport(null); setReportError(errorMessage(err)); });
  }, [prediction.data]);

  if (prediction.loading) return <Loading />;
  if (prediction.error) return <ErrorMessage message={prediction.error} />;
  const p = prediction.data;
  const back = user.role === "patient" ? "/patient/scans" : `${BASE[user.role]}/patients/${p.patient_id}`;

  return (
    <>
      <PageHeader title="MRI analysis" subtitle={`${p.original_filename} · ${fmtDate(p.created_at)}`}
        actions={<Link className="btn btn-outline" to={back}>Back</Link>} />
      <div className="grid-2 align-start">
        <Card title="MRI image"><MriImage predictionId={p.id} /></Card>
        <Card title="AI prediction">
          <ResultSummary prediction={p} />
          <ProbabilityBars probabilities={p.probabilities} predicted={p.predicted_class} />
          <Disclaimer text={p.disclaimer} />
        </Card>
      </div>
      <Card title="Medical report"
        actions={user.role === "patient" && report?.status === "final" && <DownloadPdfButton reportId={report.id} />}>
        <ErrorMessage message={reportError} />
        {report === undefined ? <Loading /> : user.role === "doctor"
          ? <ReportEditor prediction={p} report={report} onSaved={setReport} />
          : report ? <ReportView report={report} />
          : <EmptyState>{user.role === "patient" ? "Your doctor has not completed a report for this scan yet." : "No report has been written for this scan."}</EmptyState>}
      </Card>
    </>
  );
}

function ReportEditor({ prediction, report, onSaved }) {
  const { user } = useAuth();
  const isAuthor = !report || report.doctor_user_id === user.id; // the backend enforces this too
  const [canEdit, setCanEdit] = useState(!report);
  const [form, setForm] = useState({ observations: report?.observations || "", diagnosis_notes: report?.diagnosis_notes || "",
    recommendations: report?.recommendations || "" });
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });

  async function save(status) {
    setBusy(true); setError(""); setSaved("");
    try {
      const { data } = report
        ? await api.patch(`/reports/${report.id}`, { ...form, status })
        : await api.post("/reports", { prediction_id: prediction.id, ...form, status });
      onSaved(data); setCanEdit(false);
      setSaved(status === "final" ? "Report finalised. The patient can now see it." : "Draft saved.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (report && !canEdit) {
    return (
      <>
        <SuccessMessage message={saved} />
        <ReportView report={report} />
        {isAuthor && <button className="btn btn-outline" onClick={() => setCanEdit(true)}>Edit report</button>}
      </>
    );
  }
  return (
    <form className="form" onSubmit={(e) => e.preventDefault()}>
      <p className="muted small">Review the AI result and record your own clinical assessment. Drafts are visible only to doctors.</p>
      <label className="field"><span>Clinical observations</span><textarea rows={4} maxLength={10000} {...bind("observations")} /></label>
      <label className="field"><span>Diagnosis notes</span><textarea rows={4} maxLength={10000} {...bind("diagnosis_notes")} /></label>
      <label className="field"><span>Recommendations</span><textarea rows={3} maxLength={10000} {...bind("recommendations")} /></label>
      <ErrorMessage message={error} />
      <div className="actions">
        <button type="button" className="btn btn-outline" disabled={busy} onClick={() => save("draft")}>Save draft</button>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => save("final")}>Finalise report</button>
        {report && <button type="button" className="btn btn-link" onClick={() => setCanEdit(false)}>Cancel</button>}
      </div>
    </form>
  );
}

/** The current user's own audit trail. */
export function MyActivityPage() {
  const logs = useApi("/audit-logs/me", { limit: 100 });
  return (
    <>
      <PageHeader title="My activity" subtitle="Your recent actions in the system." />
      <Card>{logs.loading ? <Loading /> : <ErrorMessage message={logs.error} />}
        {logs.data && <AuditTable logs={logs.data} />}</Card>
    </>
  );
}

export function AuditTable({ logs, showUser }) {
  if (!logs.length) return <EmptyState>No activity recorded.</EmptyState>;
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Time</th>{showUser && <th>User</th>}<th>Action</th><th>Record</th></tr></thead>
        <tbody>
          {logs.map((l) => (
            <tr key={l.id}>
              <td>{fmtDate(l.created_at)}</td>
              {showUser && <td>{l.user_id ? `#${l.user_id}` : "—"}</td>}
              <td>{l.action.replaceAll("_", " ")}</td>
              <td className="muted small">{l.entity_type ? `${l.entity_type} #${l.entity_id}` : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
