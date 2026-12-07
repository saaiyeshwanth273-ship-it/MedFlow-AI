import { lazy, Suspense, type ComponentType, type ReactNode } from "react";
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

const PROTECTED_ROUTES: Array<{ path: string; Component: ComponentType }> = [
  { path: "/", Component: DashboardPage },
  { path: "/stockout", Component: StockoutRiskPage },
  { path: "/expiry", Component: ExpiryPage },
  { path: "/redistribution", Component: RedistributionPage },
  { path: "/procurement", Component: ProcurementPage },
  { path: "/insights", Component: InsightsPage },
  { path: "/demo", Component: DemoScenarioPage },
  { path: "/audit", Component: AuditLogPage },
];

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
            {PROTECTED_ROUTES.map(({ path, Component }) => (
              <Route
                key={path}
                path={path}
                element={
                  <RequireAuth>
                    <Component />
                  </RequireAuth>
                }
              />
            ))}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
