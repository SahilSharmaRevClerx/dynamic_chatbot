const API_BASE = "http://localhost:8001";

function getToken(): string | null {
  return localStorage.getItem("admin_token");
}

export function setToken(token: string) {
  localStorage.setItem("admin_token", token);
}

export function clearToken() {
  localStorage.removeItem("admin_token");
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (res.status === 401) {
    clearToken();
    window.location.href = "/login";
    throw new Error("Session expired");
  }

  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }

  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string }>("/api/admin/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  listGcpProjects: () => request<GcpProject[]>("/api/admin/gcp-projects"),
  discoverGcpProjects: () => request<DiscoveredProject[]>("/api/admin/gcp-projects/discover"),
  addGcpProject: (body: DiscoveredProject) =>
    request<GcpProject>("/api/admin/gcp-projects", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteGcpProject: (id: string) =>
    request<void>(`/api/admin/gcp-projects/${id}`, { method: "DELETE" }),

  listClients: () => request<ClientChatbot[]>("/api/admin/clients"),
  createClient: (body: { client_name: string; client_id: string; gcp_project_id?: string | null }) =>
    request<ClientChatbot>("/api/admin/clients", { method: "POST", body: JSON.stringify(body) }),
  updateClientConfig: (id: string, config: Partial<ClientChatbot["config"]>) =>
    request<ClientChatbot>(`/api/admin/clients/${id}/config`, {
      method: "PATCH",
      body: JSON.stringify(config),
    }),
  generateSa: (id: string) =>
    request<{ message: string; sa_email: string }>(`/api/admin/clients/${id}/generate-sa`, {
      method: "POST",
    }),
};

export interface GcpProject {
  id: string;
  project_name: string;
  project_id: string;
  project_number: string;
  created_at: string;
}

export interface DiscoveredProject {
  project_name: string;
  project_id: string;
  project_number: string;
}

export interface ClientChatbot {
  id: string;
  client_name: string;
  client_id: string;
  gcp_project_id: string | null;
  deployer_sa_email: string | null;
  deployment_status: string | null;
  service_url: string | null;
  config: {
    system_prompt: string;
    llm_primary_provider: string;
    llm_primary_model: string;
    llm_fallback_provider: string;
    llm_fallback_model: string;
    openai_api_key: string;
    gemini_api_key: string;
    rag_enabled: boolean;
    rag_top_k: number;
    company_name: string;
    company_logo_url: string;
  };
  created_at: string;
}
