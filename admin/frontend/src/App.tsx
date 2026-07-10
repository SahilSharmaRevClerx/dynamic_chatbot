import { BrowserRouter, Routes, Route, Navigate, Link, useLocation } from "react-router-dom";
import { AuthProvider, RequireAuth, useAuth } from "./lib/auth";
import LoginPage from "./pages/LoginPage";
import GcpProjectsPage from "./pages/GcpProjectsPage";
import ClientChatbotPage from "./pages/ClientChatbotPage";

function Layout({ children }: { children: React.ReactNode }) {
  const { logout } = useAuth();
  const location = useLocation();

  const navItem = (to: string, label: string) => (
    <Link
      to={to}
      style={{
        padding: "8px 14px",
        borderRadius: 6,
        textDecoration: "none",
        color: location.pathname === to ? "#fff" : "#333",
        background: location.pathname === to ? "#2563EB" : "transparent",
        fontWeight: 500,
      }}
    >
      {label}
    </Link>
  );

  return (
    <div style={{ minHeight: "100vh" }}>
      <header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "12px 24px",
          background: "#fff",
          borderBottom: "1px solid #e5e7eb",
        }}
      >
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <strong style={{ marginRight: 16 }}>Admin Panel</strong>
          {navItem("/gcp-projects", "GCP Projects")}
          {navItem("/client-chatbot", "Client Chatbot")}
        </div>
        <button onClick={logout} style={{ border: "none", background: "none", cursor: "pointer", color: "#666" }}>
          Log out
        </button>
      </header>
      <main style={{ padding: 24 }}>{children}</main>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/gcp-projects"
            element={
              <RequireAuth>
                <Layout>
                  <GcpProjectsPage />
                </Layout>
              </RequireAuth>
            }
          />
          <Route
            path="/client-chatbot"
            element={
              <RequireAuth>
                <Layout>
                  <ClientChatbotPage />
                </Layout>
              </RequireAuth>
            }
          />
          <Route path="*" element={<Navigate to="/gcp-projects" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
