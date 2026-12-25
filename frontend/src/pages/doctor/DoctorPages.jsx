import { useState } from "react";
import { Link } from "react-router-dom";
import { ClassBarChart, DailyLineChart, StatusBar } from "../../components/Charts";
import { Badge, Card, EmptyState, ErrorMessage, Loading, PageHeader, StatCard } from "../../components/ui";
import { fmtDay } from "../../format";
import { useApi } from "../../useApi";
import { PatientTable } from "../admin/AdminPages";

export function DoctorDashboard() {
  const dash = useApi("/doctor/dashboard");
  if (dash.loading) return <Loading />;
  if (dash.error) return <ErrorMessage message={dash.error} />;
  const d = dash.data;
  return (
    <>
      <PageHeader title="Doctor dashboard" subtitle="Overview of your assigned patients, MRI predictions and reports."
        actions={<Link className="btn btn-primary" to="/doctor/patients">Find a patient</Link>} />
      <div className="stats">
        <StatCard label="Total patients" value={d.assigned_patients} />
        <StatCard label="Total MRI predictions" value={d.total_predictions} tone="accent" />
        <StatCard label="Pending medical reports" value={d.pending_reports} tone="warning" />
        <StatCard label="Finalized medical reports" value={d.completed_reports} tone="success" />
      </div>
      <PredictionAnalytics />
      <div className="dash-split">
        <Card title="Medical report status">
          {d.total_predictions === 0 ? <EmptyState>No scans yet.</EmptyState> : (
            <StatusBar parts={[
              { key: "pending", label: "Pending review", hint: "Scans with no report yet", count: d.pending_review },
              { key: "draft", label: "Draft", hint: "Started, not finalized", count: d.draft_reports },
              { key: "final", label: "Finalized", hint: "Visible to the patient", count: d.completed_reports },
            ]} />
          )}
        </Card>
        <Card title="Recent patients" actions={<Link to="/doctor/patients">All patients</Link>}>
          <RecentPatients patients={d.recent_patients} />
        </Card>
      </div>
    </>
  );
}

/** Today in Nepal as YYYY-MM-DD, moved back by `daysAgo`. The backend counts days in Nepal time too. */
function nepalDay(daysAgo = 0) {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kathmandu", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  const day = new Date(`${today}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() - daysAgo);
  return day.toISOString().slice(0, 10);
}

const PRESETS = [["7", "Last 7 days"], ["30", "Last 30 days"], ["90", "Last 90 days"], ["365", "Last 365 days"], ["custom", "Custom range"]];

function PredictionAnalytics() {
  const [preset, setPreset] = useState("30");
  const [range, setRange] = useState({ from: nepalDay(29), to: nepalDay() });
  const { data, error, loading } = useApi("/doctor/analytics", range);

  function choosePreset(value) {
    setPreset(value);
    if (value !== "custom") setRange({ from: nepalDay(Number(value) - 1), to: nepalDay() });
  }
  const setDate = (key) => (e) => e.target.value && setRange({ ...range, [key]: e.target.value });

  return (
    <section aria-label="Prediction analytics">
      <div className="filter-row">
        <label className="field"><span>Prediction period</span>
          <select value={preset} onChange={(e) => choosePreset(e.target.value)}>
            {PRESETS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        {preset === "custom" && (
          <>
            <label className="field"><span>From</span><input type="date" value={range.from} max={range.to} onChange={setDate("from")} /></label>
            <label className="field"><span>To</span><input type="date" value={range.to} min={range.from} max={nepalDay()} onChange={setDate("to")} /></label>
          </>
        )}
      </div>
      <ErrorMessage message={error} />
      {!data && loading && <Loading />}
      {data && !error && (
        <div className={`grid-2 ${loading ? "is-refreshing" : ""}`} aria-busy={loading}>
          <Card title="Prediction distribution">
            <p className="muted small chart-note">{data.total} {data.total === 1 ? "prediction" : "predictions"} by AI-predicted category</p>
            <ClassBarChart rows={data.by_class} total={data.total} />
          </Card>
          <Card title="Prediction trend">
            <p className="muted small chart-note">Predictions per day</p>
            <DailyLineChart rows={data.by_day} />
          </Card>
        </div>
      )}
    </section>
  );
}

function RecentPatients({ patients }) {
  if (!patients.length) return <EmptyState>No patients are assigned to you yet.</EmptyState>;
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Patient</th><th className="wide-only">Registered</th><th>Updated</th><th>Reports</th><th className="wide-only" /></tr></thead>
        <tbody>
          {patients.map((p) => (
            <tr key={p.id}>
              <td><Link to={`/doctor/patients/${p.id}`}>{p.name}</Link>{p.patient_code && <div className="muted small">{p.patient_code}</div>}</td>
              <td className="wide-only">{fmtDay(p.created_at)}</td>
              <td>{fmtDay(p.updated_at)}</td>
              <td>
                <div className="row-actions">
                  {p.pending_review > 0 && <Badge status="pending" label={`${p.pending_review} pending review`} />}
                  {p.draft_reports > 0 && <Badge status="neutral" label={`${p.draft_reports} draft`} />}
                  {p.final_reports > 0 && <Badge status="final" label={`${p.final_reports} finalized`} />}
                  {p.pending_review + p.draft_reports + p.final_reports === 0 && <span className="muted small">No scans yet</span>}
                </div>
              </td>
              <td className="wide-only"><Link to={`/doctor/patients/${p.id}`} aria-label={`Open the record of ${p.name}`}>Open</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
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
