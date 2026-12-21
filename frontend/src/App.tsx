import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import { useAuth } from "./lib/auth";
import { Spinner } from "./components/ui";
import AppLayout from "./components/AppLayout";
import Landing from "./pages/Landing";
import { AcceptInvitation, ForgotPassword, Login, Register, ResetPassword, VerifyEmail } from "./pages/Auth";
import Account from "./pages/Account";
import Privacy from "./pages/Privacy";
import AdminAudit from "./pages/admin/Audit";
import Dashboard from "./pages/Dashboard";
import Documents from "./pages/Documents";
import DocumentReview from "./pages/DocumentReview";
import DataPage from "./pages/Data";
import Templates from "./pages/Templates";
import Organizations from "./pages/Organizations";
import Billing from "./pages/Billing";
import AdminLayout from "./pages/admin/AdminLayout";
import AdminOverview from "./pages/admin/Overview";
import { AdminUserDetail, AdminUsers } from "./pages/admin/Users";
import { AdminDocuments, AdminPayments, AdminPlans, AdminTemplates } from "./pages/admin/Catalog";

function Protected({ children }: { children: ReactNode }) {
  const { ready, authed } = useAuth();
  const location = useLocation();
  if (!ready)
    return (
      <div className="grid h-full place-items-center text-muted">
        <Spinner className="h-6 w-6" />
      </div>
    );
  if (!authed) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <>{children}</>;
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { ready, authed } = useAuth();
  if (ready && authed) return <Navigate to="/app" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<PublicOnly><Login /></PublicOnly>} />
      <Route path="/register" element={<PublicOnly><Register /></PublicOnly>} />
      <Route path="/forgot-password" element={<PublicOnly><ForgotPassword /></PublicOnly>} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/verify-email" element={<VerifyEmail />} />
      <Route path="/invitation" element={<AcceptInvitation />} />
      <Route path="/confidentialite" element={<Privacy />} />
      <Route path="/privacy" element={<Privacy />} />
      <Route
        path="/app"
        element={
          <Protected>
            <AppLayout />
          </Protected>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="documents" element={<Documents />} />
        <Route path="documents/:id" element={<DocumentReview />} />
        <Route path="data" element={<DataPage />} />
        <Route path="templates" element={<Templates />} />
        <Route path="organizations" element={<Organizations />} />
        <Route path="billing" element={<Billing />} />
        <Route path="account" element={<Account />} />
        <Route path="admin" element={<AdminLayout />}>
          <Route index element={<AdminOverview />} />
          <Route path="users" element={<AdminUsers />} />
          <Route path="users/:id" element={<AdminUserDetail />} />
          <Route path="documents" element={<AdminDocuments />} />
          <Route path="plans" element={<AdminPlans />} />
          <Route path="templates" element={<AdminTemplates />} />
          <Route path="payments" element={<AdminPayments />} />
          <Route path="audit" element={<AdminAudit />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
