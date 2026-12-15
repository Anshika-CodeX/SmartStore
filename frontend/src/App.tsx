import { useEffect, useState } from "react";
import {
  BarChart3,
  Bot,
  Boxes,
  ExternalLink,
  FileSpreadsheet,
  LogOut,
  Package,
  ScrollText,
  Terminal,
} from "lucide-react";
import { apiFetch, getToken, setToken } from "./api";
import type { User } from "./types";
import LoginPage from "./pages/LoginPage";
import DashboardPage from "./pages/DashboardPage";
import ProductsPage from "./pages/ProductsPage";
import InventoryPage from "./pages/InventoryPage";
import SalesPage from "./pages/SalesPage";
import PromptConsolePage from "./pages/PromptConsolePage";
import { AgentsPage, AuditLogPage } from "./pages/AgentsAndAuditPage";

type Tab = "dashboard" | "products" | "inventory" | "sales" | "prompt" | "agents" | "audit";

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(true);
  const [tab, setTab] = useState<Tab>("dashboard");

  useEffect(() => {
    if (!getToken()) {
      setChecking(false);
      return;
    }
    apiFetch<User>("/api/auth/me")
      .then(setUser)
      .catch(() => setToken(""))
      .finally(() => setChecking(false));
  }, []);

  if (checking) return <div className="min-h-screen flex items-center justify-center text-slate-500">Loading...</div>;
  if (!user) return <LoginPage onLogin={setUser} />;

  const navItems: { id: Tab; label: string; icon: typeof BarChart3; adminOnly?: boolean }[] = [
    { id: "dashboard", label: "Dashboard", icon: BarChart3 },
    { id: "prompt", label: "Prompt Console", icon: Terminal },
    { id: "products", label: "Products", icon: Package },
    { id: "inventory", label: "Inventory", icon: Boxes },
    { id: "sales", label: "Sales", icon: FileSpreadsheet },
    { id: "agents", label: "Agents & Keys", icon: Bot, adminOnly: true },
    { id: "audit", label: "Audit Log", icon: ScrollText },
  ];

  const apiBase = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") || "";

  return (
    <div className="min-h-screen flex bg-slate-50">
      <aside className="w-64 bg-slate-900 text-slate-200 flex flex-col justify-between p-4 shrink-0">
        <div className="space-y-6">
          <div className="px-2 pt-1">
            <h1 className="text-lg font-bold text-white tracking-tight">SmartStore Admin</h1>
            <p className="text-xs text-slate-400">Agentic Inventory Console</p>
          </div>

          <nav className="space-y-1">
            {navItems
              .filter((n) => !n.adminOnly || user.role === "Admin")
              .map((item) => (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                    tab === item.id ? "bg-slate-800 text-white" : "text-slate-300 hover:bg-slate-800/60"
                  }`}
                >
                  <item.icon className="w-4 h-4" />
                  {item.label}
                </button>
              ))}
          </nav>
        </div>

        <div className="space-y-3 border-t border-slate-800 pt-4">
          <a
            href={`${apiBase}/agent`}
            target="_blank"
            rel="noreferrer"
            className="flex items-center justify-between px-3 py-2 rounded-lg bg-slate-800/70 hover:bg-slate-800 text-xs text-sky-300"
          >
            <span>Agentic JSON Portal</span>
            <ExternalLink className="w-3.5 h-3.5" />
          </a>

          <div className="px-2">
            <p className="text-xs font-semibold text-white truncate">{user.full_name}</p>
            <p className="text-xs text-slate-400">{user.role}</p>
          </div>

          <button
            onClick={() => {
              setToken("");
              setUser(null);
            }}
            className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs text-slate-300 hover:bg-slate-800"
          >
            <LogOut className="w-4 h-4" /> Sign Out
          </button>
        </div>
      </aside>

      <main className="flex-1 p-6 md:p-8 overflow-y-auto">
        <header className="mb-6 flex items-center justify-between">
          <h2 className="text-xl font-bold text-slate-900 capitalize">
            {navItems.find((n) => n.id === tab)?.label}
          </h2>
          <span className="text-xs px-2.5 py-1 rounded-full bg-slate-200 text-slate-700 font-medium">
            Role: {user.role}
          </span>
        </header>

        {tab === "dashboard" && <DashboardPage user={user} />}
        {tab === "prompt" && <PromptConsolePage />}
        {tab === "products" && <ProductsPage user={user} />}
        {tab === "inventory" && <InventoryPage user={user} />}
        {tab === "sales" && <SalesPage user={user} />}
        {tab === "agents" && <AgentsPage user={user} />}
        {tab === "audit" && <AuditLogPage />}
      </main>
    </div>
  );
}
