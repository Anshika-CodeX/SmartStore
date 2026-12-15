export interface User {
  id: number;
  email: string;
  full_name: string;
  role: "Admin" | "Inventory Manager" | "Analyst";
  is_active: boolean;
}

export interface Product {
  id: number;
  sku: string;
  name: string;
  category: string;
  brand: string;
  description: string;
  price: number;
  mrp: number;
  image_url: string;
  is_active: boolean;
  stock: number;
  reorder_level: number;
  warehouse: string;
}

export interface InventoryItem {
  id: number;
  product_id: number;
  sku: string;
  product_name: string;
  category: string;
  price: number;
  quantity: number;
  reorder_level: number;
  warehouse: string;
  low_stock: boolean;
  updated_at: string;
}

export interface SaleItem {
  id: number;
  order_id: string;
  sku: string;
  product_name: string;
  category: string;
  quantity: number;
  unit_price: number;
  total_amount: number;
  channel: string;
  region: string;
  sold_at: string;
}

export interface ChartSpec {
  title: string;
  chart_type: "bar" | "line" | "pie" | "table";
  x: string;
  y: string;
  sql_safe_params: Record<string, unknown>;
}

export interface PromptResponse {
  interpreted_action: Record<string, unknown>;
  status: "executed" | "needs_confirm" | "requires_upload" | "error";
  message: string;
  data: unknown;
  chart_spec?: ChartSpec | null;
  download_url?: string | null;
  llm_mode: string;
}

export interface AgentClient {
  id: number;
  name: string;
  client_id: string;
  scopes: string[];
  rate_limit_per_min: number;
  is_active: boolean;
  created_at: string;
  last_used_at?: string | null;
  api_key?: string;
}

export interface AuditEntry {
  id: number;
  actor_type: string;
  actor_id: string;
  action: string;
  resource: string;
  status: string;
  details: string;
  created_at: string;
}
