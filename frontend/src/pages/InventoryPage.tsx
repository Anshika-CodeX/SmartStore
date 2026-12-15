import { useEffect, useRef, useState } from "react";
import { Download, Save, Upload } from "lucide-react";
import { apiFetch, downloadWithAuth, uploadFileWithAuth } from "../api";
import type { InventoryItem, User } from "../types";

export default function InventoryPage({ user }: { user: User }) {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [lowOnly, setLowOnly] = useState(false);
  const [edits, setEdits] = useState<Record<string, number>>({});
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const canWrite = user.role === "Admin" || user.role === "Inventory Manager";

  async function load() {
    try {
      const data = await apiFetch<InventoryItem[]>(`/api/inventory?low_stock_only=${lowOnly}`);
      setItems(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load inventory");
    }
  }

  useEffect(() => {
    load();
  }, [lowOnly]);

  async function saveStock(sku: string, qty: number) {
    setError("");
    try {
      await apiFetch(`/api/inventory/${sku}`, {
        method: "PATCH",
        body: JSON.stringify({ quantity: qty }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    }
  }

  async function handleUpload(file: File | undefined) {
    if (!file) return;
    setError("");
    setReport(null);
    try {
      const res = await uploadFileWithAuth("/api/inventory/upload", file);
      setReport(res);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={lowOnly} onChange={(e) => setLowOnly(e.target.checked)} className="rounded" />
          Show low-stock items only
        </label>

        <div className="flex flex-wrap items-center gap-2">
          {canWrite && (
            <>
              <input
                ref={fileRef}
                type="file"
                accept=".xlsx,.csv"
                className="hidden"
                onChange={(e) => handleUpload(e.target.files?.[0])}
              />
              <button
                onClick={() => fileRef.current?.click()}
                className="flex items-center gap-1.5 px-3 py-2 bg-slate-900 text-white rounded-lg text-sm font-medium hover:bg-slate-800"
              >
                <Upload className="w-4 h-4" /> Upload Excel/CSV
              </button>
            </>
          )}
          <button
            onClick={() => downloadWithAuth("/api/inventory/download?format=xlsx", "inventory_export.xlsx")}
            className="flex items-center gap-1.5 px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm hover:bg-slate-50"
          >
            <Download className="w-4 h-4" /> Export .xlsx
          </button>
          <button
            onClick={() => downloadWithAuth("/api/inventory/download?format=csv", "inventory_export.csv")}
            className="flex items-center gap-1.5 px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm hover:bg-slate-50"
          >
            <Download className="w-4 h-4" /> Export .csv
          </button>
        </div>
      </div>

      {error && <div className="p-3 bg-red-50 text-red-700 rounded-lg text-sm">{error}</div>}
      {report && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-sm text-emerald-900">
          Upload complete: <strong>{String(report.inserted)}</strong> inserted, <strong>{String(report.updated)}</strong> updated,{" "}
          <strong>{String(report.error_count)}</strong> errors.
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 text-xs uppercase">
            <tr>
              <th className="py-3 px-4">SKU</th>
              <th className="py-3 px-4">Product</th>
              <th className="py-3 px-4">Warehouse</th>
              <th className="py-3 px-4">Reorder Lvl</th>
              <th className="py-3 px-4">Stock</th>
              <th className="py-3 px-4">Status</th>
              {canWrite && <th className="py-3 px-4 text-right">Update</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((item) => {
              const draft = edits[item.sku] ?? item.quantity;
              return (
                <tr key={item.id} className={item.low_stock ? "bg-amber-50/60" : "hover:bg-slate-50"}>
                  <td className="py-2.5 px-4 font-mono text-xs font-semibold">{item.sku}</td>
                  <td className="py-2.5 px-4 font-medium text-slate-900">{item.product_name}</td>
                  <td className="py-2.5 px-4 text-slate-600">{item.warehouse}</td>
                  <td className="py-2.5 px-4 text-slate-600">{item.reorder_level}</td>
                  <td className="py-2.5 px-4">
                    {canWrite ? (
                      <input
                        type="number"
                        min={0}
                        value={draft}
                        onChange={(e) => setEdits({ ...edits, [item.sku]: Number(e.target.value) })}
                        className="w-20 px-2 py-1 border border-slate-300 rounded text-sm bg-white"
                      />
                    ) : (
                      item.quantity
                    )}
                  </td>
                  <td className="py-2.5 px-4">
                    <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${item.low_stock ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-700"}`}>
                      {item.low_stock ? "Low Stock" : "Healthy"}
                    </span>
                  </td>
                  {canWrite && (
                    <td className="py-2.5 px-4 text-right">
                      <button
                        onClick={() => saveStock(item.sku, draft)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 bg-slate-900 text-white rounded text-xs hover:bg-slate-800"
                      >
                        <Save className="w-3.5 h-3.5" /> Save
                      </button>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
