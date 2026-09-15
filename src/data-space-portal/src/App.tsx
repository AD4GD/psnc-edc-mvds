import { BrowserRouter, Routes, Route } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { HomePage } from "./pages/HomePage";
import { RegisterPage } from "./pages/RegisterPage";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ConnectorsPage } from "./pages/ConnectorsPage";
import { RequestVcPage } from "./pages/RequestVcPage";
import { AdminRegistrationsPage } from "./pages/AdminRegistrationsPage";
import { AdminParticipantsPage } from "./pages/AdminParticipantsPage";
import { FederatedCatalogPage } from "./pages/FederatedCatalogPage";
import { EmailConfirmedPage } from "./pages/EmailConfirmedPage";
import "./App.css";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          {/* Public routes */}
          <Route path="/" element={<HomePage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/email-confirmed" element={<EmailConfirmedPage />} />

          {/* Authenticated routes */}
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <DashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/connectors"
            element={
              <ProtectedRoute>
                <ConnectorsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/request-vc"
            element={
              <ProtectedRoute>
                <RequestVcPage />
              </ProtectedRoute>
            }
          />

          {/* Admin routes */}
          <Route
            path="/admin/registrations"
            element={
              <ProtectedRoute requireAdmin>
                <AdminRegistrationsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/participants"
            element={
              <ProtectedRoute requireAdmin>
                <AdminParticipantsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/federated-catalog"
            element={
              <ProtectedRoute requireAdmin>
                <FederatedCatalogPage />
              </ProtectedRoute>
            }
          />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
