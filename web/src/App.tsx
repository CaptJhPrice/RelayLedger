import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, TenantProvider } from "./auth/context";
import { ThemeProvider } from "./design/theme";
import { Landing } from "./routes/Landing";
import { Login } from "./routes/Login";
import { ApiDocs } from "./routes/ApiDocs";
import { Events } from "./features/events/Events";
import { EventDetail } from "./features/events/EventDetail";
import { Attempts } from "./features/events/Attempts";
import { lazy, Suspense } from "react";
import { Loading } from "./design/ui";
import { Benchmarks } from "./features/benchmarks/Benchmarks";
import { Compare } from "./features/benchmarks/Compare";
import { Lab } from "./features/lab/Lab";
import { Workers } from "./features/operations/Workers";
import { Queues } from "./features/operations/Queues";
import { DeadLetters } from "./features/operations/DeadLetters";
import { Tenants } from "./features/admin/Tenants";
import { Settings } from "./features/admin/Settings";
import { Audit } from "./features/admin/Audit";
import { RequireAuth, Shell } from "./routes/Shell";

const Overview = lazy(() =>
  import("./features/events/Overview").then((module) => ({
    default: module.Overview,
  })),
);

export function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <TenantProvider>
          <BrowserRouter>
            <a className="skip-link" href="#main">
              Skip to content
            </a>
            <Suspense
              fallback={
                <main id="main" className="center-content">
                  <Loading />
                </main>
              }
            >
              <Routes>
                <Route path="/" element={<Landing />} />
                <Route path="/login" element={<Login />} />
                <Route path="/api-docs" element={<ApiDocs />} />
                <Route element={<RequireAuth />}>
                  <Route element={<Shell />}>
                    <Route path="/overview" element={<Overview />} />
                    <Route path="/events" element={<Events />} />
                    <Route path="/lab" element={<Lab />} />
                    <Route path="/benchmarks" element={<Benchmarks />} />
                    <Route path="/compare" element={<Compare />} />
                    <Route path="/workers" element={<Workers />} />
                    <Route path="/queues" element={<Queues />} />
                    <Route path="/dead-letters" element={<DeadLetters />} />
                    <Route path="/tenants" element={<Tenants />} />
                    <Route path="/settings" element={<Settings />} />
                    <Route path="/audit" element={<Audit />} />
                    <Route path="/events/:id" element={<EventDetail />} />
                    <Route path="/events/:id/attempts" element={<Attempts />} />
                  </Route>
                </Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </Suspense>
          </BrowserRouter>
        </TenantProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
