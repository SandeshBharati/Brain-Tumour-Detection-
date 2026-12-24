import { Navigate, Route, Routes } from "react-router-dom";
import { HOME_BY_ROLE, useAuth } from "./auth/AuthContext";
import ProtectedRoute from "./auth/ProtectedRoute";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import { AdminActivity, AdminAssignments, AdminDashboard, AdminDoctors, AdminPatients } from "./pages/admin/AdminPages";
import { LoginPage, RegisterDoctorPage, RegisterPatientPage } from "./pages/AuthPages";
import { DoctorDashboard, DoctorPatients } from "./pages/doctor/DoctorPages";
import { PatientDashboard, PatientProfile, PatientReports, PatientScans } from "./pages/patient/PatientPages";
import { MyActivityPage, PatientDetailPage, PredictionDetailPage } from "./pages/SharedPages";

function Home() {
  const { user, loading } = useAuth();
  if (loading) return <Loading />;
  return <Navigate to={user ? HOME_BY_ROLE[user.role] : "/login"} replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPatientPage />} />
      <Route path="/register/doctor" element={<RegisterDoctorPage />} />

      <Route element={<ProtectedRoute role="admin" />}>
        <Route element={<Layout />}>
          <Route path="/admin" element={<AdminDashboard />} />
          <Route path="/admin/doctors" element={<AdminDoctors />} />
          <Route path="/admin/patients" element={<AdminPatients />} />
          <Route path="/admin/patients/:id" element={<PatientDetailPage />} />
          <Route path="/admin/predictions/:id" element={<PredictionDetailPage />} />
          <Route path="/admin/assignments" element={<AdminAssignments />} />
          <Route path="/admin/activity" element={<AdminActivity />} />
        </Route>
      </Route>

      <Route element={<ProtectedRoute role="doctor" />}>
        <Route element={<Layout />}>
          <Route path="/doctor" element={<DoctorDashboard />} />
          <Route path="/doctor/patients" element={<DoctorPatients />} />
          <Route path="/doctor/patients/:id" element={<PatientDetailPage />} />
          <Route path="/doctor/predictions/:id" element={<PredictionDetailPage />} />
          <Route path="/doctor/activity" element={<MyActivityPage />} />
        </Route>
      </Route>

      <Route element={<ProtectedRoute role="patient" />}>
        <Route element={<Layout />}>
          <Route path="/patient" element={<PatientDashboard />} />
          <Route path="/patient/scans" element={<PatientScans />} />
          <Route path="/patient/scans/:id" element={<PredictionDetailPage />} />
          <Route path="/patient/reports" element={<PatientReports />} />
          <Route path="/patient/profile" element={<PatientProfile />} />
        </Route>
      </Route>

      <Route path="*" element={<Home />} />
    </Routes>
  );
}
