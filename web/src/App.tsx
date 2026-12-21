import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, TenantProvider } from "./auth/context";
import { ThemeProvider } from "./design/theme";
import { Landing } from "./routes/Landing";
import { Login } from "./routes/Login";
import { ApiDocs } from "./routes/ApiDocs";
import { Overview } from "./routes/Overview";
import { RequireAuth, Shell } from "./routes/Shell";

export function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <TenantProvider>
          <BrowserRouter>
            <a className="skip-link" href="#main">
              Skip to content
            </a>
            <Routes>
              <Route path="/" element={<Landing />} />
              <Route path="/login" element={<Login />} />
              <Route path="/api-docs" element={<ApiDocs />} />
              <Route element={<RequireAuth />}>
                <Route element={<Shell />}>
                  <Route path="/overview" element={<Overview />} />
                </Route>
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </TenantProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
