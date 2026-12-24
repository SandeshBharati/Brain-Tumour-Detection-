import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { PredictionTable } from "../../components/Medical";
import { Card, ErrorMessage, Loading, PageHeader, StatCard } from "../../components/ui";
import { useApi } from "../../useApi";
import { PatientTable } from "../admin/AdminPages";
import { ReportList } from "../SharedPages";

export function DoctorDashboard() {
  const dash = useApi("/doctor/dashboard");
  const patients = useApi("/patients", { limit: 100 });
  const drafts = useApi("/reports", { report_status: "draft", limit: 10 });
  const names = useMemo(() => Object.fromEntries((patients.data || []).map((p) => [p.id, p.name])), [patients.data]);

  if (dash.loading) return <Loading />;
  if (dash.error) return <ErrorMessage message={dash.error} />;
  const d = dash.data;
  return (
    <>
      <PageHeader title="Doctor dashboard" subtitle="Your assigned patients and pending reviews."
        actions={<Link className="btn btn-primary" to="/doctor/patients">Find a patient</Link>} />
      <div className="stats">
        <StatCard label="Assigned patients" value={d.assigned_patients} />
        <StatCard label="Scans awaiting a final report" value={d.pending_reports} tone="warning" />
        <StatCard label="Completed reports" value={d.completed_reports} tone="success" />
      </div>
      <Card title="Recent patient activity (latest MRI scans)">
        <PredictionTable predictions={d.recent_predictions} patientNames={names} linkTo={(p) => `/doctor/predictions/${p.id}`} />
      </Card>
      <Card title="Draft reports">
        {drafts.loading ? <Loading /> : <ErrorMessage message={drafts.error} />}
        {drafts.data && <ReportList reports={drafts.data} role="doctor" />}
      </Card>
    </>
  );
}

export function DoctorPatients() {
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const patients = useApi("/patients", { q: search || undefined, limit: 100 });
  return (
    <>
      <PageHeader title="My patients" subtitle="Patients assigned to you by the administrator." />
      <form className="search" onSubmit={(e) => { e.preventDefault(); setSearch(q); }}>
        <input type="search" placeholder="Search by name, code or email" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search patients" />
        <button className="btn btn-outline">Search</button>
      </form>
      <Card>
        {patients.loading ? <Loading /> : <ErrorMessage message={patients.error} />}
        {patients.data && <PatientTable patients={patients.data} base="/doctor" />}
      </Card>
    </>
  );
}
