import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

const NAV = {
  admin: [["/admin", "Dashboard"], ["/admin/doctors", "Doctors"], ["/admin/patients", "Patients"],
          ["/admin/assignments", "Assignments"], ["/admin/activity", "Activity log"]],
  doctor: [["/doctor", "Dashboard"], ["/doctor/patients", "My patients"], ["/doctor/activity", "My activity"]],
  patient: [["/patient", "Dashboard"], ["/patient/scans", "My scans"], ["/patient/reports", "Medical reports"],
            ["/patient/profile", "Profile"]],
};
const ROLE_TITLE = { admin: "Administrator", doctor: "Doctor", patient: "Patient" };

const SMALL_SCREEN = "(max-width: 900px)"; // same breakpoint as styles.css
const SIDEBAR_KEY = "sidebar-hidden"; // display preference only

/** Sidebar state: beside the content on large screens (remembered), a panel over it on small ones. */
function useSidebar() {
  const [small, setSmall] = useState(() => window.matchMedia(SMALL_SCREEN).matches);
  const [hidden, setHidden] = useState(() => localStorage.getItem(SIDEBAR_KEY) === "1");
  const [panelOpen, setPanelOpen] = useState(false);

  useEffect(() => {
    const query = window.matchMedia(SMALL_SCREEN);
    const update = () => { setSmall(query.matches); setPanelOpen(false); };
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    if (!panelOpen) return undefined;
    const onKey = (e) => e.key === "Escape" && setPanelOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [panelOpen]);

  function toggle() {
    if (small) return setPanelOpen(!panelOpen);
    localStorage.setItem(SIDEBAR_KEY, hidden ? "0" : "1");
    return setHidden(!hidden);
  }
  return { open: small ? panelOpen : !hidden, showBackdrop: small && panelOpen, toggle, closePanel: () => setPanelOpen(false) };
}

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const sidebar = useSidebar();
  const scroller = useRef(null);

  useEffect(() => { scroller.current?.scrollTo(0, 0); }, [pathname]); // start each page at the top

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className={`shell ${sidebar.open ? "" : "sidebar-closed"}`}>
      <aside className="sidebar" id="sidebar">
        <div className="brand">NeuroScan<span>Brain Tumor Detection</span></div>
        <nav aria-label="Main">
          {NAV[user.role].map(([to, label]) => (
            <NavLink key={to} to={to} end={to.split("/").length === 2} onClick={sidebar.closePanel}>{label}</NavLink>
          ))}
        </nav>
      </aside>
      {sidebar.showBackdrop && <div className="sidebar-backdrop" onClick={sidebar.closePanel} aria-hidden="true" />}
      <div className="main">
        <header className="topbar">
          <div className="topbar-start">
            <button type="button" className="menu-btn" onClick={sidebar.toggle} aria-controls="sidebar"
              aria-expanded={sidebar.open} aria-label={sidebar.open ? "Hide menu" : "Show menu"} title={sidebar.open ? "Hide menu" : "Show menu"}>
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <line x1="4" y1="6" x2="20" y2="6" /><line x1="4" y1="12" x2="20" y2="12" /><line x1="4" y1="18" x2="20" y2="18" />
              </svg>
            </button>
            <span className="muted">{ROLE_TITLE[user.role]} portal</span>
          </div>
          <div className="user-menu">
            <strong className="user-name">{user.full_name}</strong>
            <button className="btn btn-outline btn-sm" onClick={handleLogout}>Log out</button>
          </div>
        </header>
        <main className="content-scroll" ref={scroller}><div className="content"><Outlet /></div></main>
      </div>
    </div>
  );
}
