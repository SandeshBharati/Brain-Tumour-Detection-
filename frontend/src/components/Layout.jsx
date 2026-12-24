import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

const NAV = {
  admin: [["/admin", "Dashboard"], ["/admin/doctors", "Doctors"], ["/admin/patients", "Patients"],
          ["/admin/assignments", "Assignments"], ["/admin/activity", "Activity log"]],
  doctor: [["/doctor", "Dashboard"], ["/doctor/patients", "My patients"], ["/doctor/activity", "My activity"]],
  patient: [["/patient", "Dashboard"], ["/patient/scans", "My scans"], ["/patient/reports", "Medical reports"],
            ["/patient/profile", "Profile"]],
};
const ROLE_TITLE = { admin: "Administrator", doctor: "Doctor", patient: "Patient" };

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">NeuroScan<span>Brain Tumor Detection</span></div>
        <nav aria-label="Main">
          {NAV[user.role].map(([to, label]) => (
            <NavLink key={to} to={to} end={to.split("/").length === 2}>{label}</NavLink>
          ))}
        </nav>
      </aside>
      <div className="main">
        <header className="topbar">
          <span className="muted">{ROLE_TITLE[user.role]} portal</span>
          <div className="user-menu">
            <span><strong>{user.full_name}</strong></span>
            <button className="btn btn-outline btn-sm" onClick={handleLogout}>Log out</button>
          </div>
        </header>
        <main className="content"><Outlet /></main>
      </div>
    </div>
  );
}
