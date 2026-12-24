import { Navigate, Outlet, useLocation } from "react-router-dom";
import { Loading } from "../components/ui";
import { HOME_BY_ROLE, useAuth } from "./AuthContext";

/** Only logged-in users with the given role may see the nested routes.
 *  This is for navigation only; the backend enforces every permission itself. */
export default function ProtectedRoute({ role }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Loading label="Checking your session…" />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (role && user.role !== role) return <Navigate to={HOME_BY_ROLE[user.role] || "/login"} replace />;
  return <Outlet />;
}
