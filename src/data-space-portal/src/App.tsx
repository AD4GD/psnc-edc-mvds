import { BrowserRouter, Navigate, Routes, Route } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { HomePage } from "./pages/HomePage";
import { RegisterPage } from "./pages/RegisterPage";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ConnectorsPage } from "./pages/ConnectorsPage";
import { ConnectorCredentialsPage } from "./pages/ConnectorCredentialsPage";
import { AdminRegistrationsPage } from "./pages/AdminRegistrationsPage";
import { AdminParticipantsPage } from "./pages/AdminParticipantsPage";
import { AdminDataspacePage } from "./pages/AdminDataspacePage";
import { FederatedCatalogPage } from "./pages/FederatedCatalogPage";
import { CatalogCredentialsPage } from "./pages/CatalogCredentialsPage";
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
            path="/connectors/:connectorId"
            element={
              <ProtectedRoute>
                <ConnectorCredentialsPage />
              </ProtectedRoute>
            }
          />
          {/* Old bookmarks: credentials are requested on the connector's screen. */}
          <Route path="/request-vc" element={<Navigate to="/connectors" replace />} />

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
          <Route
            path="/admin/federated-catalog/credentials"
            element={
              <ProtectedRoute requireAdmin>
                <CatalogCredentialsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/dataspace"
            element={
              <ProtectedRoute requireAdmin>
                <AdminDataspacePage />
              </ProtectedRoute>
            }
          />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
