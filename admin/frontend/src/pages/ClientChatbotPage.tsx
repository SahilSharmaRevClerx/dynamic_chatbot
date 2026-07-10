import { FormEvent, useEffect, useState } from "react";
import { api, ClientChatbot, GcpProject } from "../lib/api";

export default function ClientChatbotPage() {
  const [clients, setClients] = useState<ClientChatbot[]>([]);
  const [gcpProjects, setGcpProjects] = useState<GcpProject[]>([]);
  const [selected, setSelected] = useState<ClientChatbot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [newName, setNewName] = useState("");
  const [newSlug, setNewSlug] = useState("");
  const [newProjectId, setNewProjectId] = useState("");

  const load = async () => {
    try {
      const [c, p] = await Promise.all([api.listClients(), api.listGcpProjects()]);
      setClients(c);
      setGcpProjects(p);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load data");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await api.createClient({
        client_name: newName,
        client_id: newSlug,
        gcp_project_id: newProjectId || null,
      });
      setNewName("");
      setNewSlug("");
      setNewProjectId("");
      await load();
      setSelected(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create client chatbot");
    }
  };

  const handleGenerateSa = async () => {
    if (!selected) return;
    setSaving(true);
    setError(null);
    try {
      await api.generateSa(selected.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to set up WIF");
    } finally {
      setSaving(false);
    }
  };

  const handleSaveConfig = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await api.updateClientConfig(selected.id, selected.config);
      setSelected(updated);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save config");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ display: "grid", gridTemplateColumns: "280px 1fr", gap: 24 }}>
      <div style={{ background: "#fff", borderRadius: 8, padding: 16 }}>
        <h3 style={{ marginTop: 0 }}>Clients</h3>
        {clients.map((c) => (
          <div
            key={c.id}
            onClick={() => setSelected(c)}
            style={{
              padding: 8,
              borderRadius: 6,
              cursor: "pointer",
              background: selected?.id === c.id ? "#e8effd" : "transparent",
              marginBottom: 4,
            }}
          >
            <div style={{ fontWeight: 500 }}>{c.client_name}</div>
            <div style={{ fontSize: 12, color: "#666" }}>{c.client_id}</div>
          </div>
        ))}

        <hr style={{ margin: "16px 0" }} />
        <h4>New Client Chatbot</h4>
        <form onSubmit={handleCreate}>
          <input
            placeholder="Client name"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            required
            style={{ width: "100%", padding: 8, marginBottom: 8, border: "1px solid #ccc", borderRadius: 4 }}
          />
          <input
            placeholder="client-slug"
            value={newSlug}
            onChange={(e) => setNewSlug(e.target.value)}
            required
            style={{ width: "100%", padding: 8, marginBottom: 8, border: "1px solid #ccc", borderRadius: 4 }}
          />
          <select
            value={newProjectId}
            onChange={(e) => setNewProjectId(e.target.value)}
            style={{ width: "100%", padding: 8, marginBottom: 8, border: "1px solid #ccc", borderRadius: 4 }}
          >
            <option value="">Choose GCP project (optional)</option>
            {gcpProjects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.project_name} ({p.project_id})
              </option>
            ))}
          </select>
          <button
            type="submit"
            style={{ width: "100%", padding: 8, background: "#2563EB", color: "#fff", border: "none", borderRadius: 4, cursor: "pointer" }}
          >
            Create
          </button>
        </form>
      </div>

      <div style={{ background: "#fff", borderRadius: 8, padding: 24 }}>
        {error && <p style={{ color: "#c0392b" }}>{error}</p>}
        {!selected ? (
          <p style={{ color: "#666" }}>Select a client chatbot to configure it.</p>
        ) : (
          <>
            <h2 style={{ marginTop: 0 }}>{selected.client_name}</h2>

            <section style={{ marginBottom: 24 }}>
              <h4>GCP / WIF</h4>
              <p style={{ fontSize: 13, color: "#666" }}>
                Deployer SA: {selected.deployer_sa_email || <em>not set up</em>}
              </p>
              <button
                onClick={handleGenerateSa}
                disabled={saving || !selected.gcp_project_id}
                style={{ padding: "8px 16px", cursor: "pointer" }}
              >
                {selected.deployer_sa_email ? "Re-run WIF Setup" : "Setup WIF"}
              </button>
              {!selected.gcp_project_id && (
                <p style={{ fontSize: 12, color: "#c0392b" }}>Link a GCP project to this client first.</p>
              )}
            </section>

            <form onSubmit={handleSaveConfig}>
              <h4>Branding</h4>
              <label style={{ display: "block", marginBottom: 8 }}>
                Company name
                <input
                  value={selected.config.company_name}
                  onChange={(e) => setSelected({ ...selected, config: { ...selected.config, company_name: e.target.value } })}
                  style={{ width: "100%", padding: 8, border: "1px solid #ccc", borderRadius: 4 }}
                />
              </label>

              <h4>System Prompt</h4>
              <textarea
                value={selected.config.system_prompt}
                onChange={(e) => setSelected({ ...selected, config: { ...selected.config, system_prompt: e.target.value } })}
                rows={5}
                style={{ width: "100%", padding: 8, border: "1px solid #ccc", borderRadius: 4, marginBottom: 16 }}
              />

              <h4>LLM Configuration</h4>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 16 }}>
                <label>
                  Primary provider
                  <select
                    value={selected.config.llm_primary_provider}
                    onChange={(e) =>
                      setSelected({ ...selected, config: { ...selected.config, llm_primary_provider: e.target.value } })
                    }
                    style={{ width: "100%", padding: 8, border: "1px solid #ccc", borderRadius: 4 }}
                  >
                    <option value="openai">OpenAI</option>
                    <option value="gemini">Gemini</option>
                  </select>
                </label>
                <label>
                  Primary model
                  <input
                    value={selected.config.llm_primary_model}
                    onChange={(e) =>
                      setSelected({ ...selected, config: { ...selected.config, llm_primary_model: e.target.value } })
                    }
                    style={{ width: "100%", padding: 8, border: "1px solid #ccc", borderRadius: 4 }}
                  />
                </label>
                <label>
                  OpenAI API key
                  <input
                    type="password"
                    value={selected.config.openai_api_key}
                    onChange={(e) =>
                      setSelected({ ...selected, config: { ...selected.config, openai_api_key: e.target.value } })
                    }
                    style={{ width: "100%", padding: 8, border: "1px solid #ccc", borderRadius: 4 }}
                  />
                </label>
                <label>
                  Gemini API key
                  <input
                    type="password"
                    value={selected.config.gemini_api_key}
                    onChange={(e) =>
                      setSelected({ ...selected, config: { ...selected.config, gemini_api_key: e.target.value } })
                    }
                    style={{ width: "100%", padding: 8, border: "1px solid #ccc", borderRadius: 4 }}
                  />
                </label>
              </div>

              <h4>RAG</h4>
              <label style={{ display: "block", marginBottom: 8 }}>
                <input
                  type="checkbox"
                  checked={selected.config.rag_enabled}
                  onChange={(e) => setSelected({ ...selected, config: { ...selected.config, rag_enabled: e.target.checked } })}
                />{" "}
                Enable RAG (knowledge sources managed once ingestion is built)
              </label>

              <button
                type="submit"
                disabled={saving}
                style={{ padding: "10px 20px", background: "#2563EB", color: "#fff", border: "none", borderRadius: 4, cursor: "pointer" }}
              >
                {saving ? "Saving..." : "Save Configuration"}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
