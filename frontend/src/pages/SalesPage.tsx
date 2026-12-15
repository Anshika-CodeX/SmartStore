import { useEffect, useRef, useState } from "react";
import { Download, Upload } from "lucide-react";
import { apiFetch, downloadWithAuth, uploadFileWithAuth } from "../api";
import type { SaleItem, User } from "../types";

export default function SalesPage({ user }: { user: User }) {
  const [sales, setSales] = useState<SaleItem[]>([]);
  const [days, setDays] = useState(30);
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const canWrite = user.role === "Admin" || user.role === "Inventory Manager";

  async function load() {
    try {
      const data = await apiFetch<SaleItem[]>(`/api/sales?days=${days}`);
      setSales(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sales");
    }
  }

  useEffect(() => {
    load();
  }, [days]);

  async function handleUpload(file: File | undefined) {
    if (!file) return;
    setError("");
    setReport(null);
    try {
      const res = await uploadFileWithAuth("/api/sales/upload", file);
      setReport(res);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="text-sm text-slate-600">Window:</span>
          {[7, 30, 90].map((d) => (
            <button
              key={d}
              onClick={() => setDays(d)}
              className={`px-3 py-1.5 rounded-lg text-sm font-medium ${days === d ? "bg-slate-900 text-white" : "bg-white border border-slate-300 text-slate-700"}`}
            >
              Last {d}d
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {canWrite && (
            <>
              <input ref={fileRef} type="file" accept=".xlsx,.csv" className="hidden" onChange={(e) => handleUpload(e.target.files?.[0])} />
              <button
                onClick={() => fileRef.current?.click()}
                className="flex items-center gap-1.5 px-3 py-2 bg-slate-900 text-white rounded-lg text-sm font-medium hover:bg-slate-800"
              >
                <Upload className="w-4 h-4" /> Upload Sales CSV/Excel
              </button>
            </>
          )}
          <button
            onClick={() => downloadWithAuth(`/api/sales/download?format=csv&days=${days}`, "sales_export.csv")}
            className="flex items-center gap-1.5 px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm hover:bg-slate-50"
          >
            <Download className="w-4 h-4" /> Export .csv
          </button>
          <button
            onClick={() => downloadWithAuth(`/api/sales/download?format=xlsx&days=${days}`, "sales_export.xlsx")}
            className="flex items-center gap-1.5 px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm hover:bg-slate-50"
          >
            <Download className="w-4 h-4" /> Export .xlsx
          </button>
        </div>
      </div>

      {error && <div className="p-3 bg-red-50 text-red-700 rounded-lg text-sm">{error}</div>}
      {report && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-sm text-emerald-900">
          Sales upload complete: <strong>{String(report.inserted)}</strong> rows inserted, <strong>{String(report.error_count)}</strong> errors.
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 text-xs uppercase">
            <tr>
              <th className="py-3 px-4">Order ID</th>
              <th className="py-3 px-4">SKU</th>
              <th className="py-3 px-4">Product</th>
              <th className="py-3 px-4">Qty</th>
              <th className="py-3 px-4">Total</th>
              <th className="py-3 px-4">Channel</th>
              <th className="py-3 px-4">Region</th>
              <th className="py-3 px-4">Sold At</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {sales.map((s) => (
              <tr key={s.id} className="hover:bg-slate-50">
                <td className="py-2.5 px-4 font-mono text-xs">{s.order_id}</td>
                <td className="py-2.5 px-4 font-mono text-xs font-semibold">{s.sku}</td>
                <td className="py-2.5 px-4">{s.product_name}</td>
                <td className="py-2.5 px-4">{s.quantity}</td>
                <td className="py-2.5 px-4 font-medium">₹{s.total_amount.toLocaleString("en-IN")}</td>
                <td className="py-2.5 px-4 text-slate-600">{s.channel}</td>
                <td className="py-2.5 px-4 text-slate-600">{s.region}</td>
                <td className="py-2.5 px-4 text-xs text-slate-500">{new Date(s.sold_at).toLocaleDateString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
