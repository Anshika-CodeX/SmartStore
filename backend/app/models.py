from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(String(255), default="")

    users = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    role = relationship("Role", back_populates="users")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False, index=True)
    category = Column(String(100), nullable=False, index=True)
    brand = Column(String(100), default="SmartStore")
    description = Column(Text, default="")
    price = Column(Float, nullable=False)
    mrp = Column(Float, nullable=False)
    image_url = Column(String(500), default="")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    variants = relationship("Variant", back_populates="product", cascade="all, delete-orphan")
    inventory = relationship("Inventory", back_populates="product", uselist=False, cascade="all, delete-orphan")
    sales = relationship("Sale", back_populates="product")


class Variant(Base):
    __tablename__ = "variants"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    variant_sku = Column(String(80), unique=True, nullable=False, index=True)
    size = Column(String(30), nullable=False)
    color = Column(String(50), nullable=False)
    additional_price = Column(Float, default=0.0)

    product = relationship("Product", back_populates="variants")


class Inventory(Base):
    __tablename__ = "inventory"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), unique=True, nullable=False)
    sku = Column(String(64), unique=True, nullable=False, index=True)
    quantity = Column(Integer, nullable=False, default=0)
    reorder_level = Column(Integer, nullable=False, default=15)
    warehouse = Column(String(100), default="Gurugram-DC-01")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    product = relationship("Product", back_populates="inventory")


class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(String(64), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    sku = Column(String(64), nullable=False, index=True)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    total_amount = Column(Float, nullable=False)
    channel = Column(String(50), default="D2C-Web")
    region = Column(String(80), default="Delhi NCR")
    sold_at = Column(DateTime(timezone=True), nullable=False, index=True)

    product = relationship("Product", back_populates="sales")


class Agent(Base):
    __tablename__ = "agents"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    client_id = Column(String(80), unique=True, nullable=False, index=True)
    api_key_hash = Column(String(255), nullable=False)
    scopes = Column(String(500), nullable=False)
    rate_limit_per_min = Column(Integer, default=60)
    is_active = Column(Boolean, default=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    last_used_at = Column(DateTime(timezone=True), nullable=True)


class SavedDashboard(Base):
    __tablename__ = "saved_dashboards"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(150), nullable=False)
    prompt_text = Column(String(500), nullable=False)
    chart_spec_json = Column(Text, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, index=True)
    actor_type = Column(String(20), nullable=False)  # human | agent | system
    actor_id = Column(String(120), nullable=False)
    action = Column(String(100), nullable=False)
    resource = Column(String(120), nullable=False)
    status = Column(String(30), nullable=False)  # success | denied | error
    details = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)
