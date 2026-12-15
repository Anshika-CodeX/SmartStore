import { useEffect, useState, type FormEvent } from "react";
import { Bot, CheckCircle2, KeyRound, Plus, ShieldAlert } from "lucide-react";
import { apiFetch } from "../api";
import type { AgentClient, AuditEntry, User } from "../types";

const ALL_SCOPES = ["catalog:read", "catalog:write", "inventory:read", "inventory:write", "sales:read", "admin:read"];

export function AgentsPage({ user }: { user: User }) {
  const [agents, setAgents] = useState<AgentClient[]>([]);
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<string[]>(["catalog:read", "inventory:read"]);
  const [createdKey, setCreatedKey] = useState<{ client_id: string; api_key: string } | null>(null);
  const [error, setError] = useState("");

  async function load() {
    try {
      const data = await apiFetch<AgentClient[]>("/api/agents");
      setAgents(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load agents");
    }
  }

  useEffect(() => {
    if (user.role === "Admin") load();
  }, [user.role]);

  if (user.role !== "Admin") {
    return (
      <div className="p-6 bg-amber-50 border border-amber-200 rounded-xl text-amber-900 text-sm flex items-center gap-2">
        <ShieldAlert className="w-5 h-5" /> Only Admins can create or manage Agent API clients.
      </div>
    );
  }

  function toggleScope(sc: string) {
    setScopes((prev) => (prev.includes(sc) ? prev.filter((s) => s !== sc) : [...prev, sc]));
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setError("");
    setCreatedKey(null);
    try {
      const res = await apiFetch<AgentClient & { api_key: string }>("/api/agents", {
        method: "POST",
        body: JSON.stringify({ name, scopes, rate_limit_per_min: 60 }),
      });
      setCreatedKey({ client_id: res.client_id, api_key: res.api_key });
      setName("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create agent");
    }
  }

  async function toggleStatus(a: AgentClient) {
    try {
      const action = a.is_active ? "revoke" : "activate";
      await apiFetch(`/api/agents/${a.client_id}/${action}`, { method: "POST" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update agent");
    }
  }

  return (
    <div className="space-y-6">
      <form onSubmit={handleCreate} className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
        <h3 className="font-semibold text-slate-900 flex items-center gap-2">
          <Bot className="w-5 h-5" /> Create New Agent Client
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Agent Name</label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Replenishment Bot"
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Scopes</label>
            <div className="flex flex-wrap gap-2">
              {ALL_SCOPES.map((sc) => (
                <label key={sc} className="inline-flex items-center gap-1.5 text-xs bg-slate-100 px-2.5 py-1.5 rounded-md cursor-pointer">
                  <input type="checkbox" checked={scopes.includes(sc)} onChange={() => toggleScope(sc)} />
                  <span className="font-mono">{sc}</span>
                </label>
              ))}
            </div>
          </div>
        </div>
        <button type="submit" className="inline-flex items-center gap-1.5 px-4 py-2 bg-slate-900 text-white rounded-lg text-sm font-medium hover:bg-slate-800">
          <Plus className="w-4 h-4" /> Generate Agent Key
        </button>
      </form>

      {error && <div className="p-3 bg-red-50 text-red-700 rounded-lg text-sm">{error}</div>}

      {createdKey && (
        <div className="p-4 bg-emerald-50 border border-emerald-300 rounded-xl space-y-1">
          <div className="flex items-center gap-2 font-semibold text-emerald-900 text-sm">
            <KeyRound className="w-4 h-4" /> Save this API Key now — it is shown only once!
          </div>
          <p className="text-xs font-mono text-emerald-900">client_id: {createdKey.client_id}</p>
          <p className="text-xs font-mono text-emerald-900 break-all">api_key: {createdKey.api_key}</p>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 text-xs uppercase">
            <tr>
              <th className="py-3 px-4">Name</th>
              <th className="py-3 px-4">Client ID</th>
              <th className="py-3 px-4">Scopes</th>
              <th className="py-3 px-4">Status</th>
              <th className="py-3 px-4 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {agents.map((a) => (
              <tr key={a.id}>
                <td className="py-3 px-4 font-medium">{a.name}</td>
                <td className="py-3 px-4 font-mono text-xs">{a.client_id}</td>
                <td className="py-3 px-4">
                  <div className="flex flex-wrap gap-1">
                    {a.scopes.map((s) => (
                      <span key={s} className="px-2 py-0.5 bg-slate-100 rounded text-xs font-mono">{s}</span>
                    ))}
                  </div>
                </td>
                <td className="py-3 px-4">
                  <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${a.is_active ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-700"}`}>
                    {a.is_active ? "Active" : "Revoked"}
                  </span>
                </td>
                <td className="py-3 px-4 text-right">
                  <button
                    onClick={() => toggleStatus(a)}
                    className={`px-3 py-1 rounded text-xs font-medium ${a.is_active ? "bg-red-50 text-red-700 hover:bg-red-100" : "bg-emerald-50 text-emerald-700 hover:bg-emerald-100"}`}
                  >
                    {a.is_active ? "Revoke" : "Activate"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function AuditLogPage() {
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [actorType, setActorType] = useState("");
  const [error, setError] = useState("");

  async function load() {
    try {
      const qs = actorType ? `?actor_type=${actorType}` : "";
      const data = await apiFetch<AuditEntry[]>(`/api/audit${qs}`);
      setLogs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit log");
    }
  }

  useEffect(() => {
    load();
  }, [actorType]);

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <span className="text-sm text-slate-600">Actor filter:</span>
        {["", "human", "agent", "system"].map((t) => (
          <button
            key={t || "all"}
            onClick={() => setActorType(t)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium ${actorType === t ? "bg-slate-900 text-white" : "bg-white border border-slate-300 text-slate-700"}`}
          >
            {t ? t.toUpperCase() : "ALL"}
          </button>
        ))}
      </div>

      {error && <div className="p-3 bg-red-50 text-red-700 rounded-lg text-sm">{error}</div>}

      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 text-xs uppercase">
            <tr>
              <th className="py-3 px-4">Time</th>
              <th className="py-3 px-4">Actor</th>
              <th className="py-3 px-4">Action</th>
              <th className="py-3 px-4">Resource</th>
              <th className="py-3 px-4">Status</th>
              <th className="py-3 px-4">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {logs.map((l) => (
              <tr key={l.id} className="hover:bg-slate-50">
                <td className="py-2.5 px-4 text-xs text-slate-500 whitespace-nowrap">{new Date(l.created_at).toLocaleString()}</td>
                <td className="py-2.5 px-4 text-xs">
                  <span className="px-1.5 py-0.5 rounded bg-slate-100 font-mono mr-1.5">{l.actor_type}</span>
                  <span className="font-medium">{l.actor_id}</span>
                </td>
                <td className="py-2.5 px-4 font-mono text-xs">{l.action}</td>
                <td className="py-2.5 px-4 font-mono text-xs text-slate-600">{l.resource}</td>
                <td className="py-2.5 px-4">
                  <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${l.status === "success" ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-700"}`}>
                    {l.status === "success" && <CheckCircle2 className="w-3 h-3" />}
                    {l.status}
                  </span>
                </td>
                <td className="py-2.5 px-4 text-xs text-slate-600 max-w-xs truncate">{l.details}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
