const API_BASE =
  (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") || "";

interface BlobResponse {
  blob: Blob;
  headers: Headers;
}

export function getToken(): string {
  return localStorage.getItem("bb_token") || "";
}

export function setToken(token: string): void {
  if (token) localStorage.setItem("bb_token", token);
  else localStorage.removeItem("bb_token");
}

function parseErrorMessage(data: unknown, status: number): string {
  if (typeof data === "object" && data !== null) {
    const error = data as { detail?: unknown; error?: { message?: unknown }; message?: unknown };
    for (const candidate of [error.detail, error.error?.message, error.message]) {
      if (typeof candidate === "string" && candidate) return candidate;
    }
  }
  if (typeof data === "string" && data) return data;
  return `Request failed (${status})`;
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  responseType: "json" | "blob" = "json",
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (responseType === "blob") {
    if (!res.ok) {
      const text = await res.text();
      let data: unknown = null;
      try {
        data = text ? JSON.parse(text) : null;
      } catch {
        data = text;
      }
      throw new Error(parseErrorMessage(data, res.status));
    }
    return { blob: await res.blob(), headers: res.headers } as T;
  }

  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) throw new Error(parseErrorMessage(data, res.status));
  return data as T;
}

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  return apiRequest<T>(path, options);
}

export async function downloadWithAuth(path: string, fallbackName: string): Promise<void> {
  const { blob, headers } = await apiRequest<BlobResponse>(path, {}, "blob");
  const disp = headers.get("content-disposition") || "";
  const match = /filename="?([^"]+)"?/i.exec(disp);
  const filename = match ? match[1] : fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function uploadFileWithAuth(path: string, file: File): Promise<Record<string, unknown>> {
  const form = new FormData();
  form.append("file", file);
  return apiFetch<Record<string, unknown>>(path, { method: "POST", body: form });
}
