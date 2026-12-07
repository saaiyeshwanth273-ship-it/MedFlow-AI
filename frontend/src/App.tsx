import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { StatusBanner } from "./components/StatusBanner";
import { useAuth } from "./context/AuthContext";

const LoginPage = lazy(() => import("./pages/LoginPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const StockoutRiskPage = lazy(() => import("./pages/StockoutRiskPage"));
const ExpiryPage = lazy(() => import("./pages/ExpiryPage"));
const RedistributionPage = lazy(() => import("./pages/RedistributionPage"));
const ProcurementPage = lazy(() => import("./pages/ProcurementPage"));
const InsightsPage = lazy(() => import("./pages/InsightsPage"));
const DemoScenarioPage = lazy(() => import("./pages/DemoScenarioPage"));
const AuditLogPage = lazy(() => import("./pages/AuditLogPage"));

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return <StatusBanner kind="info" message="Verifying session..." />;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<StatusBanner kind="info" message="Loading view..." />}>
        <Routes>
        <Route element={<Layout />}>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <RequireAuth>
                <DashboardPage />
              </RequireAuth>
            }
          />
          <Route
            path="/stockout"
            element={
              <RequireAuth>
                <StockoutRiskPage />
              </RequireAuth>
            }
          />
          <Route
            path="/expiry"
            element={
              <RequireAuth>
                <ExpiryPage />
              </RequireAuth>
            }
          />
          <Route
            path="/redistribution"
            element={
              <RequireAuth>
                <RedistributionPage />
              </RequireAuth>
            }
          />
          <Route
            path="/procurement"
            element={
              <RequireAuth>
                <ProcurementPage />
              </RequireAuth>
            }
          />
          <Route
            path="/insights"
            element={
              <RequireAuth>
                <InsightsPage />
              </RequireAuth>
            }
          />
          <Route
            path="/demo"
            element={
              <RequireAuth>
                <DemoScenarioPage />
              </RequireAuth>
            }
          />
          <Route
            path="/audit"
            element={
              <RequireAuth>
                <AuditLogPage />
              </RequireAuth>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
        </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
