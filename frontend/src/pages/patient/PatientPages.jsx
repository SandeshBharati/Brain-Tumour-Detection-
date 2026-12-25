import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api, { errorMessage } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { PredictionTable, ProbabilityBars, ResultSummary, UploadForm } from "../../components/Medical";
import { Card, Disclaimer, ErrorMessage, Loading, NEPAL_PHONE_HINT, PageHeader, PhoneInput, StatCard, SuccessMessage } from "../../components/ui";
import { ageFrom, fmtDay } from "../../format";
import { useApi } from "../../useApi";
import { ReportList } from "../SharedPages";

export function PatientDashboard() {
  const profile = useApi("/patients/me");
  const predictions = useApi("/predictions", { limit: 5 });
  const reports = useApi("/reports", { limit: 5 });
  const [latest, setLatest] = useState(null);
  const navigate = useNavigate();

  if (profile.loading) return <Loading />;
  if (profile.error) return <ErrorMessage message={profile.error} />;
  const p = profile.data;
  return (
    <>
      <PageHeader title={`Welcome, ${p.name}`} subtitle="Upload MRI scans and view your results and reports." />
      <div className="stats">
        <StatCard label="Age" value={ageFrom(p.date_of_birth)} />
        <StatCard label="Recent scans" value={predictions.data?.length ?? "—"} tone="accent" />
        <StatCard label="Medical reports" value={reports.data?.length ?? "—"} tone="success" />
      </div>
      <div className="grid-2 align-start">
        <Card title="Upload a new MRI scan">
          <UploadForm onUploaded={(data) => { setLatest(data); predictions.reload(); }} />
        </Card>
        <Card title="Latest result">
          {latest ? (
            <>
              <ResultSummary prediction={latest} />
              <ProbabilityBars probabilities={latest.probabilities} predicted={latest.predicted_class} />
              <Disclaimer text={latest.disclaimer} />
              <button className="btn btn-outline" onClick={() => navigate(`/patient/scans/${latest.id}`)}>View full details</button>
            </>
          ) : <p className="muted">Results of a new upload appear here. A doctor reviews every AI result.</p>}
        </Card>
      </div>
      <Card title="Recent scans" actions={<Link to="/patient/scans">All scans</Link>}>
        {predictions.loading ? <Loading /> : <ErrorMessage message={predictions.error} />}
        {predictions.data && <PredictionTable predictions={predictions.data} linkTo={(x) => `/patient/scans/${x.id}`} />}
      </Card>
      <Card title="Medical reports" actions={<Link to="/patient/reports">All reports</Link>}>
        {reports.data && <ReportList reports={reports.data} role="patient" />}
      </Card>
    </>
  );
}

export function PatientScans() {
  const predictions = useApi("/predictions", { limit: 100 });
  return (
    <>
      <PageHeader title="My MRI scans" subtitle="Your prediction history." />
      <Card>
        {predictions.loading ? <Loading /> : <ErrorMessage message={predictions.error} />}
        {predictions.data && <PredictionTable predictions={predictions.data} linkTo={(x) => `/patient/scans/${x.id}`} />}
      </Card>
      <Disclaimer />
    </>
  );
}

export function PatientReports() {
  const reports = useApi("/reports", { limit: 100 });
  return (
    <>
      <PageHeader title="Medical reports" subtitle="Reports completed by your doctors. These cannot be edited." />
      <Card>
        {reports.loading ? <Loading /> : <ErrorMessage message={reports.error} />}
        {reports.data && <ReportList reports={reports.data} role="patient" />}
      </Card>
    </>
  );
}

export function PatientProfile() {
  const { user, setUser } = useAuth();
  const profile = useApi("/patients/me");
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  if (profile.loading) return <Loading />;
  if (profile.error) return <ErrorMessage message={profile.error} />;
  const p = profile.data;

  async function save(e) {
    e.preventDefault(); setError(""); setMessage("");
    try {
      const { data } = await api.patch("/patients/me", { name: form.name, phone: form.phone || null });
      profile.setData(data); setUser({ ...user, full_name: data.name }); setForm(null); setMessage("Profile updated.");
    } catch (err) { setError(errorMessage(err)); }
  }

  return (
    <>
      <PageHeader title="My profile" actions={!form && <button className="btn btn-outline" onClick={() => setForm({ name: p.name, phone: p.phone || "" })}>Edit</button>} />
      <SuccessMessage message={message} />
      <Card>
        {form ? (
          <form className="form" onSubmit={save}>
            <label className="field"><span>Name</span><input required maxLength={100} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
            <label className="field"><span>Mobile number</span><PhoneInput value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
              <small className="muted">{NEPAL_PHONE_HINT}</small></label>
            <ErrorMessage message={error} />
            <div className="actions"><button className="btn btn-primary">Save</button><button type="button" className="btn btn-link" onClick={() => setForm(null)}>Cancel</button></div>
          </form>
        ) : (
          <dl className="details">
            <dt>Name</dt><dd>{p.name}</dd>
            <dt>Email</dt><dd>{user.email}</dd>
            <dt>Username</dt><dd>{user.username}</dd>
            <dt>Date of birth</dt><dd>{fmtDay(p.date_of_birth)} (age {ageFrom(p.date_of_birth)})</dd>
            <dt>Gender</dt><dd className="cap">{p.gender}</dd>
            <dt>Phone</dt><dd>{p.phone || "—"}</dd>
          </dl>
        )}
      </Card>
      <p className="muted small">To change your date of birth or gender, contact the clinic administrator.</p>
    </>
  );
}
