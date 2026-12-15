"""LLM Prompt Interpreter with Gemini Function-Calling + Deterministic Rule-Based Fallback."""
from __future__ import annotations

import json
import re
from typing import Any

import httpx

from .config import get_settings

TOOL_DECLARATIONS = [
    {
        "name": "create_product",
        "description": "Create a new product in the catalog with SKU, name, price, stock, and optional category.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING"},
                "sku": {"type": "STRING"},
                "price": {"type": "NUMBER"},
                "stock": {"type": "INTEGER"},
                "category": {"type": "STRING"},
            },
            "required": ["name", "sku", "price"],
        },
    },
    {
        "name": "list_low_stock",
        "description": "Show products with stock below a threshold.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"threshold": {"type": "INTEGER"}},
        },
    },
    {
        "name": "search_products",
        "description": "Search or list products by keyword or category.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"query": {"type": "STRING"}, "category": {"type": "STRING"}},
        },
    },
    {
        "name": "update_stock",
        "description": "Update stock quantity of an existing product SKU.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"sku": {"type": "STRING"}, "quantity": {"type": "INTEGER"}},
            "required": ["sku", "quantity"],
        },
    },
    {
        "name": "delete_product",
        "description": "Delete a product by SKU (destructive action).",
        "parameters": {
            "type": "OBJECT",
            "properties": {"sku": {"type": "STRING"}},
            "required": ["sku"],
        },
    },
    {
        "name": "export_data",
        "description": "Download or export inventory or sales as Excel (.xlsx) or CSV (.csv).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "dataset": {"type": "STRING", "enum": ["inventory", "sales"]},
                "format": {"type": "STRING", "enum": ["xlsx", "csv"]},
                "days": {"type": "INTEGER"},
            },
            "required": ["dataset", "format"],
        },
    },
    {
        "name": "trigger_upload",
        "description": "Prompt the UI to open the file upload picker for inventory or sales.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"dataset": {"type": "STRING", "enum": ["inventory", "sales"]}},
        },
    },
    {
        "name": "render_dashboard",
        "description": "Build a safe dashboard chart spec using one of the whitelisted queries.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING"},
                "chart_type": {"type": "STRING", "enum": ["bar", "line", "pie", "table"]},
                "query_name": {
                    "type": "STRING",
                    "enum": [
                        "sales_by_category",
                        "top_products_by_revenue",
                        "sales_trend_daily",
                        "sales_by_channel",
                        "sales_by_region",
                        "low_stock",
                        "inventory_by_category",
                    ],
                },
                "days": {"type": "INTEGER"},
                "limit": {"type": "INTEGER"},
                "threshold": {"type": "INTEGER"},
            },
            "required": ["title", "chart_type", "query_name"],
        },
    },
]

QUERY_AXIS_MAP = {
    "sales_by_category": ("category", "revenue"),
    "top_products_by_revenue": ("product", "revenue"),
    "sales_trend_daily": ("date", "revenue"),
    "sales_by_channel": ("channel", "revenue"),
    "sales_by_region": ("region", "revenue"),
    "low_stock": ("sku", "stock"),
    "inventory_by_category": ("category", "stock"),
}


def _normalize_dashboard_action(args: dict[str, Any]) -> dict[str, Any]:
    qname = args.get("query_name", "sales_by_category")
    x, y = QUERY_AXIS_MAP.get(qname, ("category", "revenue"))
    return {
        "action": "render_dashboard",
        "requires_confirm": False,
        "params": {
            "title": args.get("title") or qname.replace("_", " ").title(),
            "chart_type": args.get("chart_type", "bar"),
            "x": x,
            "y": y,
            "sql_safe_params": {
                "query_name": qname,
                "days": int(args.get("days") or 30),
                "limit": int(args.get("limit") or 10),
                "threshold": int(args.get("threshold") or 15),
            },
        },
    }


def parse_with_fallback(prompt_text: str) -> dict[str, Any]:
    """Deterministic regex & keyword parser so Prompt Console works without GEMINI_API_KEY."""
    text = prompt_text.strip()
    lower = text.lower()

    # 1. Upload trigger
    if any(k in lower for k in ["upload inventory", "import inventory", "upload sales", "import sales"]):
        dataset = "sales" if "sales" in lower else "inventory"
        return {"action": "trigger_upload", "requires_confirm": False, "params": {"dataset": dataset}}

    # 2. Download / Export
    if any(k in lower for k in ["download", "export"]):
        dataset = "sales" if "sales" in lower else "inventory"
        fmt = "csv" if "csv" in lower else "xlsx"
        m_days = re.search(r"(\d+)\s*days?", lower)
        days = int(m_days.group(1)) if m_days else None
        return {
            "action": "export_data",
            "requires_confirm": False,
            "params": {"dataset": dataset, "format": fmt, "days": days},
        }

    # 3. Delete product (destructive -> requires_confirm = True)
    m_del = re.search(r"(?:delete|remove)\s+(?:product\s+)?(?:sku\s*)?([A-Za-z0-9_-]+)", text, re.IGNORECASE)
    if m_del and any(w in lower for w in ["delete", "remove"]):
        sku = m_del.group(1).upper()
        return {"action": "delete_product", "requires_confirm": True, "params": {"sku": sku}}

    # 4. Update stock
    m_upd = re.search(
        r"(?:update|set|change)\s+(?:stock|inventory|qty|quantity)\s+(?:of\s+|for\s+)?(?:sku\s*)?([A-Za-z0-9_-]+)\s+(?:to\s+|=?\s*)(\d+)",
        text,
        re.IGNORECASE,
    )
    if m_upd:
        return {
            "action": "update_stock",
            "requires_confirm": False,
            "params": {"sku": m_upd.group(1).upper(), "quantity": int(m_upd.group(2))},
        }

    # 5. Add / Create product
    if any(lower.startswith(p) for p in ["add product", "create product", "new product"]):
        m_sku = re.search(r"\bsku\s+([A-Za-z0-9_-]+)", text, re.IGNORECASE)
        m_price = re.search(r"\bprice\s+(\d+(?:\.\d+)?)", text, re.IGNORECASE)
        m_stock = re.search(r"\b(?:stock|qty|quantity)\s+(\d+)", text, re.IGNORECASE)
        m_cat = re.search(r"\bcategory\s+([A-Za-z0-9 &_-]+?)(?:\s+(?:sku|price|stock)\b|$)", text, re.IGNORECASE)
        # Name is text between "product" and first keyword (sku/price/stock/category)
        m_name = re.search(
            r"(?:add|create|new)\s+product\s+(.+?)(?=\s+\b(?:sku|price|stock|qty|quantity|category)\b|$)",
            text,
            re.IGNORECASE,
        )
        name = (m_name.group(1).strip(" '\"") if m_name else "New SmartStore Product")
        sku = (m_sku.group(1).upper() if m_sku else f"BB-NEW-{abs(hash(name)) % 1000:03d}")
        price = float(m_price.group(1)) if m_price else 1999.0
        stock = int(m_stock.group(1)) if m_stock else 25
        cat = m_cat.group(1).strip() if m_cat else "Apparel"
        return {
            "action": "create_product",
            "requires_confirm": False,
            "params": {"name": name, "sku": sku, "price": price, "stock": stock, "category": cat},
        }

    # 6. Low stock listing / dashboard
    m_below = re.search(r"(?:stock|inventory)\s+(?:below|under|less than|<)\s+(\d+)", lower)
    if m_below or "low stock" in lower:
        threshold = int(m_below.group(1)) if m_below else 15
        if "dashboard" in lower or "chart" in lower:
            return _normalize_dashboard_action({
                "title": f"Low Stock Products (<= {threshold} units)",
                "chart_type": "bar",
                "query_name": "low_stock",
                "threshold": threshold,
                "limit": 15,
            })
        return {"action": "list_low_stock", "requires_confirm": False, "params": {"threshold": threshold}}

    # 7. Dashboards & Analytics
    m_days = re.search(r"(\d+)\s*days?", lower)
    days = int(m_days.group(1)) if m_days else 30
    m_top = re.search(r"top\s+(\d+)", lower)
    limit = int(m_top.group(1)) if m_top else 10

    if "top" in lower and ("product" in lower or "revenue" in lower or "selling" in lower):
        return _normalize_dashboard_action({
            "title": f"Top {limit} Products by Revenue (Last {days} Days)",
            "chart_type": "bar",
            "query_name": "top_products_by_revenue",
            "days": days,
            "limit": limit,
        })
    if "channel" in lower:
        return _normalize_dashboard_action({
            "title": f"Sales by Channel (Last {days} Days)",
            "chart_type": "pie",
            "query_name": "sales_by_channel",
            "days": days,
        })
    if "region" in lower or "city" in lower:
        return _normalize_dashboard_action({
            "title": f"Sales by Region (Last {days} Days)",
            "chart_type": "bar",
            "query_name": "sales_by_region",
            "days": days,
        })
    if "trend" in lower or "daily" in lower or "over time" in lower:
        return _normalize_dashboard_action({
            "title": f"Daily Sales Trend (Last {days} Days)",
            "chart_type": "line",
            "query_name": "sales_trend_daily",
            "days": days,
        })
    if "inventory" in lower and "category" in lower:
        return _normalize_dashboard_action({
            "title": "Inventory Stock by Category",
            "chart_type": "pie",
            "query_name": "inventory_by_category",
        })
    if "sales" in lower or "revenue" in lower or "dashboard" in lower or "category" in lower:
        chart_type = "pie" if "pie" in lower else ("line" if "line" in lower else ("table" if "table" in lower else "bar"))
        return _normalize_dashboard_action({
            "title": f"Sales by Category (Last {days} Days)",
            "chart_type": chart_type,
            "query_name": "sales_by_category",
            "days": days,
        })

    # 8. Search / Show products fallback
    m_search = re.search(r"(?:show|find|search|list)\s+(?:products?\s+)?(.+)", text, re.IGNORECASE)
    query_str = m_search.group(1).strip() if m_search else text
    return {"action": "search_products", "requires_confirm": False, "params": {"query": query_str}}


async def interpret_prompt(prompt_text: str) -> tuple[dict[str, Any], str]:
    """Use Gemini API function-calling when GEMINI_API_KEY is configured; fallback cleanly otherwise."""
    settings = get_settings()
    if not settings.gemini_api_key:
        return parse_with_fallback(prompt_text), "rule-based-fallback"

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    )
    payload = {
        "system_instruction": {
            "parts": [
                {
                    "text": (
                        "You are an e-commerce admin assistant for SmartStore. "
                        "Always convert the user's natural language command into exactly one function call "
                        "from the provided tools. Never generate SQL."
                    )
                }
            ]
        },
        "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
        "tools": [{"function_declarations": TOOL_DECLARATIONS}],
        "tool_config": {"function_calling_config": {"mode": "ANY"}},
    }

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        parts = data["candidates"][0]["content"]["parts"]
        for part in parts:
            fc = part.get("functionCall")
            if fc:
                name = fc["name"]
                args = fc.get("args") or {}
                if name == "render_dashboard":
                    return _normalize_dashboard_action(args), f"gemini:{settings.gemini_model}"
                return {
                    "action": name,
                    "requires_confirm": name == "delete_product",
                    "params": args,
                }, f"gemini:{settings.gemini_model}"
    except Exception:
        pass

    return parse_with_fallback(prompt_text), "rule-based-fallback"
