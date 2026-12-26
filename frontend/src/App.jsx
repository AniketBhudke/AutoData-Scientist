import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./context/AuthContext";
import { DatasetProvider } from "./context/DatasetContext";
import { ChatProvider } from "./context/ChatContext";
import AdminLayout from "./components/AdminLayout";
import UserLayout from "./components/UserLayout";
import RequireDataset from "./components/RequireDataset";
import { Loading } from "./components/ui";
import Login from "./pages/Login";
import LandingPage from "./pages/LandingPage";
import StatusPage from "./pages/StatusPage";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Datasets = lazy(() => import("./pages/Datasets"));
const DataQuality = lazy(() => import("./pages/DataQuality"));
const Explore = lazy(() => import("./pages/Explore"));
const MLStudio = lazy(() => import("./pages/MLStudio"));
const Predictions = lazy(() => import("./pages/Predictions"));
const Anomalies = lazy(() => import("./pages/Anomalies"));
const Assistant = lazy(() => import("./pages/Assistant"));
const Recommendations = lazy(() => import("./pages/Recommendations"));
const Reports = lazy(() => import("./pages/Reports"));
const Monitor = lazy(() => import("./pages/Monitor"));
const Settings = lazy(() => import("./pages/Settings"));
const PersonalDashboard = lazy(() => import("./pages/PersonalDashboard"));
const PinnedBoard = lazy(() => import("./pages/PinnedBoard"));
const Schedules = lazy(() => import("./pages/Schedules"));

const AdminConsole = lazy(() => import("./pages/AdminConsole"));
const AdminUserManagement = lazy(() => import("./pages/AdminUserManagement"));
const AdminWorkspaceManagement = lazy(() => import("./pages/AdminWorkspaceManagement"));
const AdminRolePermissions = lazy(() => import("./pages/AdminRolePermissions"));
const AdminModelGovernance = lazy(() => import("./pages/AdminModelGovernance"));
const AdminAuditLogs = lazy(() => import("./pages/AdminAuditLogs"));
const AdminSystemHealth = lazy(() => import("./pages/AdminSystemHealth"));
const AdminPlatformSettings = lazy(() => import("./pages/AdminPlatformSettings"));
const AdminProfile = lazy(() => import("./pages/AdminProfile"));

const need = (el) => <RequireDataset>{el}</RequireDataset>;

export default function App() {
  const { user, loading } = useAuth();
  if (loading) return <Loading label="Starting IntelliPulse AI…" />;

  if (!user) {
    return (
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<Login />} />
        <Route path="/status" element={<StatusPage />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  if (user.role === "admin") {
    return (
      <Suspense fallback={<Loading label="Loading Admin Control Center…" />}>
        <Routes>
          <Route path="/status" element={<StatusPage />} />
          <Route element={<AdminLayout />}>
            <Route path="/admin" element={<Navigate to="/admin/dashboard" replace />} />
            <Route path="/admin/dashboard" element={<AdminConsole />} />
            <Route path="/admin/users" element={<AdminUserManagement />} />
            <Route path="/admin/workspaces" element={<AdminWorkspaceManagement />} />
            <Route path="/admin/permissions" element={<AdminRolePermissions />} />
            <Route path="/admin/governance" element={<AdminModelGovernance />} />
            <Route path="/admin/audit" element={<AdminAuditLogs />} />
            <Route path="/admin/health" element={<AdminSystemHealth />} />
            <Route path="/admin/settings" element={<AdminPlatformSettings />} />
            <Route path="/admin/profile" element={<AdminProfile />} />
          </Route>
          <Route path="*" element={<Navigate to="/admin/dashboard" replace />} />
        </Routes>
      </Suspense>
    );
  }

  return (
    <DatasetProvider key={user.id}>
      <ChatProvider key={user.id}>
        <Suspense fallback={<Loading label="Loading Analytics Workspace…" />}>
          <Routes>
            <Route path="/status" element={<StatusPage />} />
            <Route path="/admin/*" element={<Navigate to="/dashboard" replace />} />
            <Route path="/admin" element={<Navigate to="/dashboard" replace />} />
            <Route element={<UserLayout />}>
              <Route index element={<Navigate to="/dashboard" replace />} />
              <Route path="/dashboard" element={<PersonalDashboard />} />
              <Route path="/dataset-dashboard" element={need(<Dashboard />)} />
              <Route path="/boards" element={<PinnedBoard />} />
              <Route path="/datasets" element={<Datasets />} />
              <Route path="/quality" element={need(<DataQuality />)} />
              <Route path="/explore" element={need(<Explore />)} />
              <Route path="/ml" element={need(<MLStudio />)} />
              <Route path="/ml-studio" element={<Navigate to="/ml" replace />} />
              <Route path="/predictions" element={need(<Predictions />)} />
              <Route path="/anomalies" element={need(<Anomalies />)} />
              <Route path="/assistant" element={need(<Assistant />)} />
              <Route path="/recommendations" element={need(<Recommendations />)} />
              <Route path="/reports" element={<Reports />} />
              <Route path="/schedules" element={<Schedules />} />
              <Route path="/monitor" element={need(<Monitor />)} />
              <Route path="/settings" element={<Settings />} />
              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Route>
          </Routes>
        </Suspense>
      </ChatProvider>
    </DatasetProvider>
  );
}
