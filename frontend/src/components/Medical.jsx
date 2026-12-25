import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { errorMessage } from "../api/client";
import { CLASS_LABELS, classLabel, fmtDate, pct } from "../format";
import { Badge, EmptyState, ErrorMessage, Loading } from "./ui";

/** Class probabilities as horizontal bars, highest first. */
export function ProbabilityBars({ probabilities, predicted }) {
  const rows = Object.entries(probabilities).sort((a, b) => b[1] - a[1]);
  return (
    <div className="prob-list">
      {rows.map(([name, value]) => (
        <div key={name} className="prob-row">
          <span className="prob-label">{CLASS_LABELS[name] || name}</span>
          <div className="prob-track" aria-hidden="true">
            <div className={`prob-fill ${name === predicted ? "is-top" : ""}`} style={{ width: `${value * 100}%` }} />
          </div>
          <span className="prob-value">{pct(value)}</span>
        </div>
      ))}
    </div>
  );
}

/** Loads the MRI image through the authenticated API (images are not public files). */
export function MriImage({ predictionId }) {
  const [src, setSrc] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let url;
    api.get(`/predictions/${predictionId}/image`, { responseType: "blob" })
      .then(({ data }) => { url = URL.createObjectURL(data); setSrc(url); })
      .catch(() => setError("Image unavailable."));
    return () => url && URL.revokeObjectURL(url);
  }, [predictionId]);
  if (error) return <div className="mri-frame muted">{error}</div>;
  return <div className="mri-frame">{src ? <img src={src} alt="MRI scan" /> : <Loading label="Loading image…" />}</div>;
}

/** Upload an MRI. Patients omit patientId (the backend uses their own record). */
export function UploadForm({ patientId, onUploaded }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function choose(e) {
    const f = e.target.files[0] || null;
    setError("");
    if (f && !/\.(jpe?g|png)$/i.test(f.name)) { setError("Choose a JPG or PNG image."); setFile(null); return; }
    if (f && f.size > 10 * 1024 * 1024) { setError("The image must be 10 MB or smaller."); setFile(null); return; }
    setFile(f);
    if (preview) URL.revokeObjectURL(preview);
    setPreview(f ? URL.createObjectURL(f) : null);
  }

  async function submit(e) {
    e.preventDefault();
    if (!file) return;
    setBusy(true); setError("");
    const form = new FormData();
    form.append("file", file);
    if (patientId) form.append("patient_id", patientId);
    try {
      const { data } = await api.post("/predict", form);
      setFile(null); setPreview(null); e.target.reset();
      onUploaded?.(data);
    } catch (err) {
      setError(errorMessage(err, "The image could not be analysed."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="upload" onSubmit={submit}>
      <label className="file-drop">
        <input type="file" accept=".jpg,.jpeg,.png" onChange={choose} disabled={busy} />
        {preview ? <img src={preview} alt="Selected MRI preview" /> : <span>Choose an MRI image (JPG or PNG, up to 10 MB)</span>}
      </label>
      <ErrorMessage message={error} />
      <button className="btn btn-primary" disabled={!file || busy}>{busy ? "Analysing… (this can take a few seconds)" : "Upload and analyse"}</button>
    </form>
  );
}

/** Prediction summary card. */
export function ResultSummary({ prediction }) {
  return (
    <div className="result">
      <div>
        <span className="muted small">AI-predicted category</span>
        <div className="result-class">{classLabel(prediction.predicted_class)}</div>
      </div>
      <div>
        <span className="muted small">Confidence</span>
        <div className="result-conf">{pct(prediction.confidence)}</div>
      </div>
    </div>
  );
}

export function PredictionTable({ predictions, linkTo, patientNames }) {
  if (!predictions.length) return <EmptyState>No MRI scans yet.</EmptyState>;
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Date</th>{patientNames && <th>Patient</th>}<th>AI result</th><th>Confidence</th><th>File</th><th /></tr></thead>
        <tbody>
          {predictions.map((p) => (
            <tr key={p.id}>
              <td>{fmtDate(p.created_at)}</td>
              {patientNames && <td>{patientNames[p.patient_id] || `#${p.patient_id}`}</td>}
              <td><Badge status="neutral" label={classLabel(p.predicted_class)} /></td>
              <td>{pct(p.confidence)}</td>
              <td className="muted small">{p.original_filename}</td>
              <td><Link to={linkTo(p)}>View</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Downloads a final report through the authenticated API. The backend refuses drafts and other people's reports. */
export function DownloadPdfButton({ reportId, className = "btn btn-primary" }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function download() {
    setBusy(true); setError("");
    try {
      const { data } = await api.get(`/reports/${reportId}/pdf`, { responseType: "blob" });
      const url = URL.createObjectURL(data);
      const link = document.createElement("a");
      link.href = url;
      link.download = `medical-report-${reportId}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000); // let the browser start saving first
    } catch (err) {
      setError(errorMessage(err, "The report could not be downloaded. Please try again."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <button type="button" className={className} disabled={busy} onClick={download}
        aria-label={`Download report ${reportId} as PDF`}>{busy ? "Preparing…" : "Download PDF"}</button>
      <ErrorMessage message={error} />
    </div>
  );
}

export function ReportView({ report }) {
  return (
    <div className="report">
      <div className="report-meta">
        <Badge status={report.status} label={report.status === "final" ? "Final" : "Draft"} />
        <span className="muted small">By {report.doctor_name}{report.finalized_at && ` · finalized ${fmtDate(report.finalized_at)}`} · updated {fmtDate(report.updated_at)}</span>
      </div>
      {[["Observations", report.observations], ["Diagnosis notes", report.diagnosis_notes], ["Recommendations", report.recommendations]].map(([label, text]) => (
        <div key={label}><h3>{label}</h3><p className="pre">{text || <span className="muted">Not provided.</span>}</p></div>
      ))}
    </div>
  );
}

export { Loading, ErrorMessage };
