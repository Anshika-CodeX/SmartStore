import { useEffect, useState } from "react";
import { AlertTriangle, Bot, IndianRupee, Package, ShoppingBag, Trash2 } from "lucide-react";
import { apiFetch } from "../api";
import DynamicChart from "../components/DynamicChart";
import type { ChartSpec, User } from "../types";

interface OverviewData {
  kpis: {
    total_products: number;
    total_stock_units: number;
    low_stock_count: number;
    revenue_30d: number;
    orders_30d: number;
    active_agents: number;
  };
  sales_by_category: Record<string, unknown>[];
  daily_trend: Record<string, unknown>[];
  sales_by_channel: Record<string, unknown>[];
  low_stock_items: Record<string, unknown>[];
}

interface SavedDash {
  id: number;
  title: string;
  prompt_text: string;
  chart_spec: ChartSpec;
  data: Record<string, unknown>[];
}

export default function DashboardPage({ user }: { user: User }) {
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [saved, setSaved] = useState<SavedDash[]>([]);
  const [error, setError] = useState("");

  async function load() {
    try {
      const [ov, sv] = await Promise.all([
        apiFetch<OverviewData>("/api/dashboard/overview"),
        apiFetch<SavedDash[]>("/api/dashboards"),
      ]);
      setOverview(ov);
      setSaved(sv);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function removeSaved(id: number) {
    try {
      await apiFetch(`/api/dashboards/${id}`, { method: "DELETE" });
      setSaved((prev) => prev.filter((s) => s.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  if (error) return <div className="p-4 bg-red-50 text-red-700 rounded-lg text-sm">{error}</div>;
  if (!overview) return <div className="p-8 text-slate-500 text-sm">Loading overview...</div>;

  const { kpis } = overview;
  const cards = [
    { label: "30d Revenue", value: `₹${kpis.revenue_30d.toLocaleString("en-IN")}`, icon: IndianRupee, tone: "text-emerald-600 bg-emerald-50" },
    { label: "30d Orders", value: kpis.orders_30d, icon: ShoppingBag, tone: "text-blue-600 bg-blue-50" },
    { label: "Catalog SKUs", value: `${kpis.total_products} (${kpis.total_stock_units} units)`, icon: Package, tone: "text-slate-700 bg-slate-100" },
    { label: "Low Stock Alerts", value: kpis.low_stock_count, icon: AlertTriangle, tone: "text-amber-600 bg-amber-50" },
    { label: "Active Agents", value: kpis.active_agents, icon: Bot, tone: "text-indigo-600 bg-indigo-50" },
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {cards.map((c) => (
          <div key={c.label} className="bg-white rounded-xl border border-slate-200 p-4 flex items-center gap-3">
            <div className={`p-2.5 rounded-lg ${c.tone}`}>
              <c.icon className="w-5 h-5" />
            </div>
            <div>
              <p className="text-xs text-slate-500">{c.label}</p>
              <p className="text-lg font-semibold text-slate-900">{c.value}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Revenue by Category (Last 30 Days)</h3>
          <DynamicChart
            spec={{ title: "Sales by Category", chart_type: "bar", x: "category", y: "revenue", sql_safe_params: {} }}
            data={overview.sales_by_category}
          />
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Daily Sales Trend (Last 30 Days)</h3>
          <DynamicChart
            spec={{ title: "Daily Revenue", chart_type: "line", x: "date", y: "revenue", sql_safe_params: {} }}
            data={overview.daily_trend}
          />
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Sales by Channel</h3>
          <DynamicChart
            spec={{ title: "Sales by Channel", chart_type: "pie", x: "channel", y: "revenue", sql_safe_params: {} }}
            data={overview.sales_by_channel}
          />
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Low Stock Watchlist (&le; 15 units)</h3>
          <DynamicChart
            spec={{ title: "Low Stock", chart_type: "table", x: "sku", y: "stock", sql_safe_params: {} }}
            data={overview.low_stock_items}
          />
        </div>
      </div>

      {saved.length > 0 && (
        <div className="space-y-4">
          <h2 className="text-base font-semibold text-slate-900">Saved Prompt Dashboards</h2>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {saved.map((dash) => (
              <div key={dash.id} className="bg-white rounded-xl border border-slate-200 p-5">
                <div className="flex items-start justify-between mb-3">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900">{dash.title}</h3>
                    <p className="text-xs text-slate-500">Prompt: &ldquo;{dash.prompt_text}&rdquo;</p>
                  </div>
                  {user.role !== "Analyst" && (
                    <button
                      onClick={() => removeSaved(dash.id)}
                      className="text-slate-400 hover:text-red-600 p-1"
                      title="Delete saved dashboard"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
                <DynamicChart spec={dash.chart_spec} data={dash.data} />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
