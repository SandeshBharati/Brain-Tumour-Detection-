export const CLASS_LABELS = { glioma: "Glioma", meningioma: "Meningioma", notumor: "No Tumor", pituitary: "Pituitary Tumor" };
export const classLabel = (c) => CLASS_LABELS[c] || c;
export const pct = (v) => `${(v * 100).toFixed(1)}%`;
export const fmtDate = (v) => (v ? new Date(v).toLocaleString() : "—");
export const fmtDay = (v) => (v ? new Date(v).toLocaleDateString() : "—");
export const ageFrom = (dob) => {
  if (!dob) return "—";
  const d = new Date(dob), now = new Date();
  let age = now.getFullYear() - d.getFullYear();
  if (now < new Date(now.getFullYear(), d.getMonth(), d.getDate())) age -= 1;
  return age;
};
