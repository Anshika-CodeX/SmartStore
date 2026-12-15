import { useEffect, useState, type FormEvent } from "react";
import { Pencil, Plus, Search, Trash2, X } from "lucide-react";
import { apiFetch } from "../api";
import type { Product, User } from "../types";

export default function ProductsPage({ user }: { user: User }) {
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [error, setError] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Product | null>(null);
  const [form, setForm] = useState({ sku: "", name: "", category: "Formal Shirts", price: "2495", mrp: "2995", stock: "30" });

  const canWrite = user.role === "Admin" || user.role === "Inventory Manager";

  async function load() {
    try {
      const qs = new URLSearchParams();
      if (search) qs.set("search", search);
      if (category) qs.set("category", category);
      const [prods, cats] = await Promise.all([
        apiFetch<Product[]>(`/api/products?${qs.toString()}`),
        apiFetch<string[]>("/api/categories"),
      ]);
      setProducts(prods);
      setCategories(cats);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load products");
    }
  }

  useEffect(() => {
    load();
  }, [category]);

  function openAdd() {
    setEditing(null);
    setForm({ sku: "", name: "", category: categories[0] || "Formal Shirts", price: "2495", mrp: "2995", stock: "30" });
    setModalOpen(true);
  }

  function openEdit(p: Product) {
    setEditing(p);
    setForm({
      sku: p.sku,
      name: p.name,
      category: p.category,
      price: String(p.price),
      mrp: String(p.mrp),
      stock: String(p.stock),
    });
    setModalOpen(true);
  }

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      if (editing) {
        await apiFetch(`/api/products/${editing.sku}`, {
          method: "PUT",
          body: JSON.stringify({
            name: form.name,
            category: form.category,
            price: Number(form.price),
            mrp: Number(form.mrp),
            stock: Number(form.stock),
          }),
        });
      } else {
        await apiFetch("/api/products", {
          method: "POST",
          body: JSON.stringify({
            sku: form.sku,
            name: form.name,
            category: form.category,
            price: Number(form.price),
            mrp: Number(form.mrp),
            stock: Number(form.stock),
          }),
        });
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    }
  }

  async function handleDelete(sku: string) {
    if (!confirm(`Delete product ${sku}?`)) return;
    try {
      await apiFetch(`/api/products/${sku}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Search SKU or name..."
              className="pl-9 pr-3 py-2 border border-slate-300 rounded-lg text-sm bg-white w-64"
            />
          </div>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <button onClick={load} className="px-3 py-2 bg-slate-100 hover:bg-slate-200 rounded-lg text-sm font-medium">
            Search
          </button>
        </div>

        {canWrite && (
          <button
            onClick={openAdd}
            className="flex items-center gap-1.5 px-4 py-2 bg-slate-900 text-white rounded-lg text-sm font-medium hover:bg-slate-800"
          >
            <Plus className="w-4 h-4" /> Add Product
          </button>
        )}
      </div>

      {error && <div className="p-3 bg-red-50 text-red-700 rounded-lg text-sm">{error}</div>}

      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 text-xs uppercase">
            <tr>
              <th className="py-3 px-4">SKU</th>
              <th className="py-3 px-4">Product</th>
              <th className="py-3 px-4">Category</th>
              <th className="py-3 px-4">Price / MRP</th>
              <th className="py-3 px-4">Stock</th>
              {canWrite && <th className="py-3 px-4 text-right">Actions</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {products.map((p) => (
              <tr key={p.id} className="hover:bg-slate-50">
                <td className="py-3 px-4 font-mono text-xs font-semibold text-slate-800">{p.sku}</td>
                <td className="py-3 px-4 font-medium text-slate-900">{p.name}</td>
                <td className="py-3 px-4 text-slate-600">{p.category}</td>
                <td className="py-3 px-4">
                  <span className="font-medium">₹{p.price.toLocaleString("en-IN")}</span>
                  <span className="text-xs text-slate-400 line-through ml-1.5">₹{p.mrp.toLocaleString("en-IN")}</span>
                </td>
                <td className="py-3 px-4">
                  <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${p.stock <= p.reorder_level ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-800"}`}>
                    {p.stock}
                  </span>
                </td>
                {canWrite && (
                  <td className="py-3 px-4 text-right space-x-2">
                    <button onClick={() => openEdit(p)} className="text-slate-500 hover:text-slate-900" title="Edit">
                      <Pencil className="w-4 h-4 inline" />
                    </button>
                    <button onClick={() => handleDelete(p.sku)} className="text-slate-400 hover:text-red-600" title="Delete">
                      <Trash2 className="w-4 h-4 inline" />
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {modalOpen && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-slate-900">{editing ? `Edit ${editing.sku}` : "Add New Product"}</h3>
              <button onClick={() => setModalOpen(false)}><X className="w-5 h-5 text-slate-400" /></button>
            </div>
            <form onSubmit={handleSave} className="space-y-3">
              {!editing && (
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">SKU</label>
                  <input required value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} className="w-full px-3 py-2 border rounded-lg text-sm" placeholder="BB-FS-999" />
                </div>
              )}
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Name</label>
                <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="w-full px-3 py-2 border rounded-lg text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Category</label>
                <input required value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className="w-full px-3 py-2 border rounded-lg text-sm" />
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Price (₹)</label>
                  <input type="number" required value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} className="w-full px-3 py-2 border rounded-lg text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">MRP (₹)</label>
                  <input type="number" required value={form.mrp} onChange={(e) => setForm({ ...form, mrp: e.target.value })} className="w-full px-3 py-2 border rounded-lg text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Stock</label>
                  <input type="number" required value={form.stock} onChange={(e) => setForm({ ...form, stock: e.target.value })} className="w-full px-3 py-2 border rounded-lg text-sm" />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setModalOpen(false)} className="px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded-lg">Cancel</button>
                <button type="submit" className="px-4 py-2 text-sm bg-slate-900 text-white rounded-lg hover:bg-slate-800">Save</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
