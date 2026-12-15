import { useRef, useState, type FormEvent } from "react";
import { BookmarkPlus, Download, Play, Terminal, Upload } from "lucide-react";
import { apiFetch, downloadWithAuth, uploadFileWithAuth } from "../api";
import DynamicChart from "../components/DynamicChart";
import type { PromptResponse } from "../types";

const EXAMPLE_PROMPTS = [
  "show sales by category for last 30 days",
  "top 10 products by revenue",
  "low stock dashboard",
  "show products with stock below 10",
  "add product SmartStore Silk Scarf sku BB-ACC-888 price 1499 stock 40",
  "update stock of BB-SB-001 to 80",
  "download inventory as excel",
  "export last 30 days sales csv",
  "upload inventory",
  "delete product BB-ACC-888",
];

export default function PromptConsolePage() {
  const [prompt, setPrompt] = useState("show sales by category for last 30 days");
  const [result, setResult] = useState<PromptResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [savedNotice, setSavedNotice] = useState("");
  const [uploadReport, setUploadReport] = useState<Record<string, unknown> | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploadTarget, setUploadTarget] = useState<"inventory" | "sales">("inventory");

  async function executePrompt(confirm = false) {
    setError("");
    setSavedNotice("");
    setUploadReport(null);
    setLoading(true);
    try {
      const res = await apiFetch<PromptResponse>("/api/prompt", {
        method: "POST",
        body: JSON.stringify({ prompt, confirm }),
      });
      setResult(res);
      if (res.status === "requires_upload") {
        const ds = (res.data as { dataset?: string })?.dataset === "sales" ? "sales" : "inventory";
        setUploadTarget(ds);
        setTimeout(() => fileRef.current?.click(), 100);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Prompt execution failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    await executePrompt(false);
  }

  async function handleSaveDashboard() {
    if (!result?.chart_spec) return;
    try {
      await apiFetch("/api/dashboards", {
        method: "POST",
        body: JSON.stringify({
          title: result.chart_spec.title,
          prompt_text: prompt,
          chart_spec: result.chart_spec,
        }),
      });
      setSavedNotice("Saved to main Dashboard!");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save dashboard");
    }
  }

  async function handleFileSelected(file: File | undefined) {
    if (!file) return;
    try {
      const endpoint = uploadTarget === "sales" ? "/api/sales/upload" : "/api/inventory/upload";
      const rep = await uploadFileWithAuth(endpoint, file);
      setUploadReport(rep);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    }
  }

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
        <div className="flex items-center gap-2 text-slate-900 font-semibold">
          <Terminal className="w-5 h-5" /> Natural Language Admin Console
        </div>

        <form onSubmit={handleSubmit} className="flex gap-2">
          <input
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Type an instruction (CRUD, upload/download, or dashboard query)..."
            className="flex-1 px-4 py-2.5 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-slate-900"
          />
          <button
            type="submit"
            disabled={loading}
            className="flex items-center gap-1.5 px-5 py-2.5 bg-slate-900 text-white rounded-lg text-sm font-medium hover:bg-slate-800 disabled:opacity-50"
          >
            <Play className="w-4 h-4" /> {loading ? "Running..." : "Run"}
          </button>
        </form>

        <div className="flex flex-wrap gap-2">
          {EXAMPLE_PROMPTS.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => setPrompt(ex)}
              className="px-2.5 py-1 text-xs bg-slate-100 hover:bg-slate-200 rounded-md text-slate-700"
            >
              {ex}
            </button>
          ))}
        </div>

        <input
          ref={fileRef}
          type="file"
          accept=".xlsx,.csv"
          className="hidden"
          onChange={(e) => handleFileSelected(e.target.files?.[0])}
        />
      </div>

      {error && <div className="p-4 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">{error}</div>}

      {uploadReport && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 text-emerald-900 rounded-xl text-sm">
          File processed: {JSON.stringify(uploadReport)}
        </div>
      )}

      {result && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-xs uppercase font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-700 mr-2">
                {result.llm_mode}
              </span>
              <span className="text-sm font-medium text-slate-900">{result.message}</span>
            </div>
            {result.download_url && (
              <button
                onClick={() => downloadWithAuth(result.download_url!, "export.xlsx")}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-900 text-white rounded-lg text-xs font-medium"
              >
                <Download className="w-3.5 h-3.5" /> Download File
              </button>
            )}
            {result.status === "requires_upload" && (
              <button
                onClick={() => fileRef.current?.click()}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-900 text-white rounded-lg text-xs font-medium"
              >
                <Upload className="w-3.5 h-3.5" /> Pick File
              </button>
            )}
          </div>

          <div className="bg-slate-950 text-sky-300 rounded-lg p-3 text-xs font-mono overflow-x-auto">
            <div className="text-slate-400 mb-1">Interpreted Action JSON:</div>
            <pre>{JSON.stringify(result.interpreted_action, null, 2)}</pre>
          </div>

          {result.status === "needs_confirm" && (
            <div className="p-4 bg-amber-50 border border-amber-300 rounded-lg flex items-center justify-between gap-3">
              <p className="text-sm text-amber-900 font-medium">{result.message}</p>
              <button
                onClick={() => executePrompt(true)}
                className="px-4 py-2 bg-red-600 text-white rounded-lg text-sm font-medium hover:bg-red-700"
              >
                Confirm Delete
              </button>
            </div>
          )}

          {result.chart_spec && Array.isArray(result.data) && (
            <div className="space-y-3 pt-2 border-t border-slate-100">
              <div className="flex items-center justify-between">
                <h4 className="font-semibold text-slate-900 text-sm">{result.chart_spec.title}</h4>
                <button
                  onClick={handleSaveDashboard}
                  className="flex items-center gap-1.5 px-3 py-1.5 border border-slate-300 rounded-lg text-xs font-medium hover:bg-slate-50"
                >
                  <BookmarkPlus className="w-3.5 h-3.5" /> Save Dashboard
                </button>
              </div>
              {savedNotice && <p className="text-xs text-emerald-700 font-medium">{savedNotice}</p>}
              <DynamicChart spec={result.chart_spec} data={result.data as Record<string, unknown>[]} />
            </div>
          )}

          {!result.chart_spec && Array.isArray(result.data) && result.data.length > 0 && (
            <DynamicChart
              spec={{ title: "Results", chart_type: "table", x: "", y: "", sql_safe_params: {} }}
              data={result.data as Record<string, unknown>[]}
            />
          )}
        </div>
      )}
    </div>
  );
}
