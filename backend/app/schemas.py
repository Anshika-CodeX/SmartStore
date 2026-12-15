from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class VariantIn(BaseModel):
    variant_sku: str
    size: str
    color: str
    additional_price: float = 0.0


class VariantOut(VariantIn):
    id: int
    model_config = {"from_attributes": True}


class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=255)
    category: str = "Apparel"
    brand: str = "SmartStore"
    description: str = ""
    price: float = Field(..., gt=0)
    mrp: float | None = None
    image_url: str = ""
    stock: int = Field(0, ge=0)
    reorder_level: int = Field(15, ge=0)
    warehouse: str = "Gurugram-DC-01"
    variants: list[VariantIn] = []


class ProductUpdate(BaseModel):
    name: str | None = None
    category: str | None = None
    brand: str | None = None
    description: str | None = None
    price: float | None = Field(default=None, gt=0)
    mrp: float | None = Field(default=None, gt=0)
    image_url: str | None = None
    is_active: bool | None = None
    stock: int | None = Field(default=None, ge=0)


class ProductOut(BaseModel):
    id: int
    sku: str
    name: str
    category: str
    brand: str
    description: str
    price: float
    mrp: float
    image_url: str
    is_active: bool
    stock: int = 0
    reorder_level: int = 15
    warehouse: str = "Gurugram-DC-01"
    variants: list[VariantOut] = []


class InventoryUpdate(BaseModel):
    quantity: int = Field(..., ge=0)
    reorder_level: int | None = Field(default=None, ge=0)
    warehouse: str | None = None


class InventoryPatch(BaseModel):
    quantity: int | None = Field(default=None, ge=0)
    delta: int | None = None
    reorder_level: int | None = Field(default=None, ge=0)
    warehouse: str | None = None


class InventoryOut(BaseModel):
    id: int
    product_id: int
    sku: str
    product_name: str
    category: str
    price: float
    quantity: int
    reorder_level: int
    warehouse: str
    low_stock: bool
    updated_at: datetime


class SaleOut(BaseModel):
    id: int
    order_id: str
    sku: str
    product_name: str
    category: str
    quantity: int
    unit_price: float
    total_amount: float
    channel: str
    region: str
    sold_at: datetime


class PromptRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=1000)
    confirm: bool = False


class ChartSpec(BaseModel):
    title: str
    chart_type: Literal["bar", "line", "pie", "table"]
    x: str
    y: str
    sql_safe_params: dict[str, Any] = {}


class PromptResponse(BaseModel):
    interpreted_action: dict[str, Any]
    status: str  # executed | needs_confirm | requires_upload | error
    message: str
    data: Any = None
    chart_spec: ChartSpec | None = None
    download_url: str | None = None
    llm_mode: str = "fallback"


class SaveDashboardRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=150)
    prompt_text: str
    chart_spec: ChartSpec


class AgentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    scopes: list[str]
    rate_limit_per_min: int = Field(60, ge=5, le=1000)


class AgentOut(BaseModel):
    id: int
    name: str
    client_id: str
    scopes: list[str]
    rate_limit_per_min: int
    is_active: bool
    created_at: datetime
    last_used_at: datetime | None = None


class AgentCreatedOut(AgentOut):
    api_key: str  # Shown once on creation


class AgentLoginRequest(BaseModel):
    client_id: str
    api_key: str


class AgentTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    scopes: list[str]


class AgentEnvelope(BaseModel):
    data: Any = None
    meta: dict[str, Any] = {}
    error: dict[str, Any] | None = None
