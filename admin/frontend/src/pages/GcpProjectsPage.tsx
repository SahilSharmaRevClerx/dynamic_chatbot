import { useEffect, useState } from "react";
import { api, DiscoveredProject, GcpProject } from "../lib/api";

export default function GcpProjectsPage() {
  const [projects, setProjects] = useState<GcpProject[]>([]);
  const [discovered, setDiscovered] = useState<DiscoveredProject[]>([]);
  const [loading, setLoading] = useState(true);
  const [discovering, setDiscovering] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      setProjects(await api.listGcpProjects());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load projects");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleFetch = async () => {
    setDiscovering(true);
    setError(null);
    try {
      setDiscovered(await api.discoverGcpProjects());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch GCP projects");
    } finally {
      setDiscovering(false);
    }
  };

  const handleImport = async (p: DiscoveredProject) => {
    try {
      await api.addGcpProject(p);
      setDiscovered((prev) => prev.filter((d) => d.project_id !== p.project_id));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import project");
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Remove this GCP project from the admin panel?")) return;
    try {
      await api.deleteGcpProject(id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete project");
    }
  };

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <h2 style={{ margin: 0 }}>GCP Projects</h2>
        <button
          onClick={handleFetch}
          disabled={discovering}
          style={{ padding: "8px 16px", background: "#2563EB", color: "#fff", border: "none", borderRadius: 4, cursor: "pointer" }}
        >
          {discovering ? "Fetching..." : "Fetch Projects"}
        </button>
      </div>

      {error && <p style={{ color: "#c0392b" }}>{error}</p>}

      {discovered.length > 0 && (
        <div style={{ marginBottom: 24, background: "#fff", borderRadius: 8, padding: 16 }}>
          <h3 style={{ marginTop: 0 }}>Discovered projects (not yet imported)</h3>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ textAlign: "left", borderBottom: "1px solid #eee" }}>
                <th style={{ padding: 8 }}>Name</th>
                <th style={{ padding: 8 }}>Project ID</th>
                <th style={{ padding: 8 }}>Number</th>
                <th style={{ padding: 8 }} />
              </tr>
            </thead>
            <tbody>
              {discovered.map((p) => (
                <tr key={p.project_id} style={{ borderBottom: "1px solid #f2f2f2" }}>
                  <td style={{ padding: 8 }}>{p.project_name}</td>
                  <td style={{ padding: 8 }}>{p.project_id}</td>
                  <td style={{ padding: 8 }}>{p.project_number}</td>
                  <td style={{ padding: 8 }}>
                    <button onClick={() => handleImport(p)} style={{ cursor: "pointer" }}>
                      Import
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div style={{ background: "#fff", borderRadius: 8, padding: 16 }}>
        <h3 style={{ marginTop: 0 }}>Registered projects</h3>
        {loading ? (
          <p>Loading...</p>
        ) : projects.length === 0 ? (
          <p style={{ color: "#666" }}>No GCP projects registered yet. Click "Fetch Projects" to discover some via WIF.</p>
        ) : (
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ textAlign: "left", borderBottom: "1px solid #eee" }}>
                <th style={{ padding: 8 }}>Name</th>
                <th style={{ padding: 8 }}>Project ID</th>
                <th style={{ padding: 8 }}>Number</th>
                <th style={{ padding: 8 }} />
              </tr>
            </thead>
            <tbody>
              {projects.map((p) => (
                <tr key={p.id} style={{ borderBottom: "1px solid #f2f2f2" }}>
                  <td style={{ padding: 8 }}>{p.project_name}</td>
                  <td style={{ padding: 8 }}>{p.project_id}</td>
                  <td style={{ padding: 8 }}>{p.project_number}</td>
                  <td style={{ padding: 8 }}>
                    <button onClick={() => handleDelete(p.id)} style={{ cursor: "pointer", color: "#c0392b" }}>
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
