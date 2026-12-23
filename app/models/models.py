"""ORM models. Names mirror the SQL schema exactly (checked by tests/test_schema.py)."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import BigInteger, ForeignKey, String, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY, ENUM, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


def _enum(name, *values):
    return ENUM(*values, name=name, create_type=False, schema="public")


app_role = _enum("app_role", "buyer", "factory", "supplier", "oem_client", "admin")
account_status = _enum("account_status", "active", "pending_verification", "suspended")
verification_status = _enum("verification_status", "pending", "approved", "rejected", "needs_revision")
listing_kind = _enum("listing_kind", "finished_product", "raw_material")
sale_mode = _enum("sale_mode", "all", "b2b_only", "samples_retail")
rfq_status = _enum("rfq_status", "draft", "open", "quoted", "awarded", "closed", "cancelled")
quote_status = _enum("quote_status", "submitted", "negotiating", "accepted", "rejected", "expired")
order_status = _enum("order_status", "pending_payment", "in_production", "quality_check",
                     "awaiting_shipment", "shipped", "delivered", "cancelled")
thread_status = _enum("thread_status", "open", "negotiating", "preliminary_agreement", "converted_to_po", "closed")
bucket_kind = _enum("storage_bucket_kind", "public_catalog", "private_docs")

U = UUID(as_uuid=True)


def pk():
    return mapped_column(U, primary_key=True, default=uuid.uuid4)


def fk(target, nullable=False, **kw):
    return mapped_column(U, ForeignKey(target), nullable=nullable, **kw)


def created():
    return mapped_column(server_default=func.now())


def updated():
    return mapped_column(server_default=func.now(), onupdate=func.now())


def uuid_list():
    return mapped_column(ARRAY(U), default=list)


class Sector(Base):
    __tablename__ = "sectors"
    id: Mapped[uuid.UUID] = pk()
    slug: Mapped[str] = mapped_column(Text, unique=True)
    name_ar: Mapped[str]
    name_en: Mapped[str | None]
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[uuid.UUID] = mapped_column(U, primary_key=True)
    full_name: Mapped[str]
    email: Mapped[str | None]
    phone: Mapped[str | None]
    role: Mapped[str] = mapped_column(app_role, default="buyer")
    account_status: Mapped[str] = mapped_column(account_status, default="active")
    preferred_locale: Mapped[str] = mapped_column(default="ar")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = pk()
    owner_user_id: Mapped[uuid.UUID] = fk("profiles.id")
    name_ar: Mapped[str]
    name_en: Mapped[str | None]
    org_type: Mapped[str] = mapped_column(app_role, default="factory")
    country_code: Mapped[str] = mapped_column(String(2), default="EG")
    currency_code: Mapped[str] = mapped_column(String(3), default="EGP")
    governorate: Mapped[str]
    industrial_zone: Mapped[str | None]
    address: Mapped[str | None]
    phone: Mapped[str | None]
    email: Mapped[str | None]
    commercial_registry: Mapped[str | None]
    industrial_registry: Mapped[str | None]
    iso_certifications: Mapped[list] = mapped_column(JSONB, default=list)
    monthly_capacity_text: Mapped[str | None]
    moq_summary: Mapped[str | None]
    lead_time_summary: Mapped[str | None]
    about_ar: Mapped[str | None]
    is_verified: Mapped[bool] = mapped_column(default=False)
    is_featured: Mapped[bool] = mapped_column(default=False)
    sector_id: Mapped[uuid.UUID | None] = fk("sectors.id", True)
    working_hours_ar: Mapped[str | None]
    cover_asset_id: Mapped[uuid.UUID | None] = fk("storage_assets.id", True)
    activities: Mapped[list] = mapped_column(JSONB, default=list)
    response_time_hours: Mapped[int | None]
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class OrganizationMember(Base):
    __tablename__ = "organization_members"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    user_id: Mapped[uuid.UUID] = fk("profiles.id")
    member_role: Mapped[str] = mapped_column(default="member")
    created_at: Mapped[datetime] = created()


class StorageAsset(Base):
    __tablename__ = "storage_assets"
    id: Mapped[uuid.UUID] = pk()
    owner_user_id: Mapped[uuid.UUID] = fk("profiles.id")
    organization_id: Mapped[uuid.UUID | None] = mapped_column(U, nullable=True)
    bucket_kind: Mapped[str] = mapped_column(bucket_kind)
    bucket_name: Mapped[str]
    object_path: Mapped[str] = mapped_column(unique=True)
    original_filename: Mapped[str]
    mime_type: Mapped[str]
    file_size_bytes: Mapped[int] = mapped_column(BigInteger)
    is_confidential: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = created()


class FactoryVerification(Base):
    __tablename__ = "factory_verifications"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    submitted_by: Mapped[uuid.UUID] = fk("profiles.id")
    status: Mapped[str] = mapped_column(verification_status, default="pending")
    document_asset_ids: Mapped[list[uuid.UUID]] = uuid_list()
    reviewer_id: Mapped[uuid.UUID | None] = fk("profiles.id", True)
    review_notes: Mapped[str | None]
    submitted_at: Mapped[datetime] = created()
    reviewed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class FactoryMachine(Base):
    __tablename__ = "factory_machines"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    name_ar: Mapped[str]
    machine_type: Mapped[str]
    specs_ar: Mapped[str | None]
    quantity: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class Listing(Base):
    __tablename__ = "listings"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    sector_id: Mapped[uuid.UUID] = fk("sectors.id")
    listing_kind: Mapped[str] = mapped_column(listing_kind, default="finished_product")
    sku: Mapped[str | None]
    title_ar: Mapped[str]
    description_ar: Mapped[str | None]
    sale_mode: Mapped[str] = mapped_column(sale_mode, default="b2b_only")
    unit: Mapped[str] = mapped_column(default="unit")
    moq: Mapped[Decimal] = mapped_column(default=1)
    available_qty: Mapped[Decimal | None]
    indicative_price: Mapped[Decimal | None]
    currency_code: Mapped[str] = mapped_column(String(3), default="EGP")
    lead_time_days_min: Mapped[int | None]
    lead_time_days_max: Mapped[int | None]
    technical_specs: Mapped[dict] = mapped_column(JSONB, default=dict)
    is_ready_to_ship: Mapped[bool] = mapped_column(default=False)
    is_featured: Mapped[bool] = mapped_column(default=False)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()
    organization: Mapped[Organization] = relationship()
    sector: Mapped[Sector] = relationship()
    price_tiers: Mapped[list["ListingPriceTier"]] = relationship(
        cascade="all, delete-orphan", order_by="ListingPriceTier.min_qty")
    media: Mapped[list["ListingMedia"]] = relationship(
        cascade="all, delete-orphan", order_by="ListingMedia.sort_order")


class ListingPriceTier(Base):
    __tablename__ = "listing_price_tiers"
    id: Mapped[uuid.UUID] = pk()
    listing_id: Mapped[uuid.UUID] = fk("listings.id")
    min_qty: Mapped[Decimal]
    max_qty: Mapped[Decimal | None]
    unit_price: Mapped[Decimal | None]
    is_quote_required: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = created()


class ListingMedia(Base):
    __tablename__ = "listing_media"
    id: Mapped[uuid.UUID] = pk()
    listing_id: Mapped[uuid.UUID] = fk("listings.id")
    asset_id: Mapped[uuid.UUID] = fk("storage_assets.id")
    sort_order: Mapped[int] = mapped_column(default=0)
    is_primary: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = created()
    asset: Mapped[StorageAsset] = relationship()


class Rfq(Base):
    __tablename__ = "rfqs"
    id: Mapped[uuid.UUID] = pk()
    rfq_code: Mapped[str] = mapped_column(unique=True)
    buyer_user_id: Mapped[uuid.UUID] = fk("profiles.id")
    buyer_org_id: Mapped[uuid.UUID | None] = fk("organizations.id", True)
    sector_id: Mapped[uuid.UUID] = fk("sectors.id")
    title_ar: Mapped[str]
    quantity: Mapped[Decimal]
    unit: Mapped[str]
    specs_ar: Mapped[str]
    preferred_supplier_type: Mapped[str] = mapped_column(default="direct_factory")
    delivery_governorate: Mapped[str]
    expected_delivery_date: Mapped[date | None]
    closing_date: Mapped[date | None]
    nda_required: Mapped[bool] = mapped_column(default=True)
    attachment_asset_ids: Mapped[list[uuid.UUID]] = uuid_list()
    status: Mapped[str] = mapped_column(rfq_status, default="open")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class RfqQuote(Base):
    __tablename__ = "rfq_quotes"
    id: Mapped[uuid.UUID] = pk()
    rfq_id: Mapped[uuid.UUID] = fk("rfqs.id")
    supplier_org_id: Mapped[uuid.UUID] = fk("organizations.id")
    unit_price: Mapped[Decimal]
    total_price: Mapped[Decimal]
    currency_code: Mapped[str] = mapped_column(String(3), default="EGP")
    available_qty: Mapped[Decimal]
    lead_time_days: Mapped[int]
    payment_terms: Mapped[str]
    notes: Mapped[str | None]
    status: Mapped[str] = mapped_column(quote_status, default="submitted")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class OemRequest(Base):
    __tablename__ = "oem_requests"
    id: Mapped[uuid.UUID] = pk()
    request_code: Mapped[str] = mapped_column(unique=True)
    requester_user_id: Mapped[uuid.UUID] = fk("profiles.id")
    requester_org_id: Mapped[uuid.UUID | None] = fk("organizations.id", True)
    sector_id: Mapped[uuid.UUID] = fk("sectors.id")
    product_name_ar: Mapped[str]
    technical_specs_ar: Mapped[str]
    quantity: Mapped[Decimal]
    unit: Mapped[str] = mapped_column(default="unit")
    expected_delivery_date: Mapped[date | None]
    required_materials_ar: Mapped[str]
    prototype_required: Mapped[bool] = mapped_column(default=False)
    nda_required: Mapped[bool] = mapped_column(default=True)
    custom_branding: Mapped[bool] = mapped_column(default=False)
    lab_qc_required: Mapped[bool] = mapped_column(default=False)
    target_budget: Mapped[Decimal | None]
    currency_code: Mapped[str] = mapped_column(String(3), default="EGP")
    attachment_asset_ids: Mapped[list[uuid.UUID]] = uuid_list()
    additional_notes_ar: Mapped[str | None]
    status: Mapped[str] = mapped_column(rfq_status, default="open")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class OemFactoryMatch(Base):
    __tablename__ = "oem_factory_matches"
    id: Mapped[uuid.UUID] = pk()
    oem_request_id: Mapped[uuid.UUID] = fk("oem_requests.id")
    factory_org_id: Mapped[uuid.UUID] = fk("organizations.id")
    match_score: Mapped[Decimal]
    match_summary_ar: Mapped[str | None]
    estimated_days_min: Mapped[int | None]
    estimated_days_max: Mapped[int | None]
    created_at: Mapped[datetime] = created()


class ProductionCapacity(Base):
    __tablename__ = "production_capacities"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    machine_id: Mapped[uuid.UUID | None] = fk("factory_machines.id", True)
    sector_id: Mapped[uuid.UUID] = fk("sectors.id")
    line_name_ar: Mapped[str]
    machine_summary_ar: Mapped[str]
    capacity_value: Mapped[Decimal]
    capacity_unit: Mapped[str]
    available_from: Mapped[date]
    available_to: Mapped[date]
    notes_ar: Mapped[str | None]
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class CapacityBooking(Base):
    __tablename__ = "capacity_bookings"
    id: Mapped[uuid.UUID] = pk()
    capacity_id: Mapped[uuid.UUID] = fk("production_capacities.id")
    requester_user_id: Mapped[uuid.UUID] = fk("profiles.id")
    requester_org_id: Mapped[uuid.UUID | None] = fk("organizations.id", True)
    requested_hours_or_qty: Mapped[Decimal]
    start_date: Mapped[date]
    end_date: Mapped[date]
    notes: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="pending")
    created_at: Mapped[datetime] = created()


class ScrapListing(Base):
    __tablename__ = "scrap_listings"
    id: Mapped[uuid.UUID] = pk()
    organization_id: Mapped[uuid.UUID] = fk("organizations.id")
    waste_category: Mapped[str]
    title_ar: Mapped[str]
    specs_ar: Mapped[str]
    available_qty: Mapped[Decimal]
    unit: Mapped[str] = mapped_column(default="ton")
    price_per_unit: Mapped[Decimal | None]
    currency_code: Mapped[str] = mapped_column(String(3), default="EGP")
    is_negotiable: Mapped[bool] = mapped_column(default=False)
    is_lab_verified: Mapped[bool] = mapped_column(default=False)
    governorate: Mapped[str]
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class ScrapOrder(Base):
    __tablename__ = "scrap_orders"
    id: Mapped[uuid.UUID] = pk()
    scrap_listing_id: Mapped[uuid.UUID] = fk("scrap_listings.id")
    buyer_user_id: Mapped[uuid.UUID] = fk("profiles.id")
    buyer_org_id: Mapped[uuid.UUID | None] = fk("organizations.id", True)
    quantity: Mapped[Decimal]
    offered_price_per_unit: Mapped[Decimal | None]
    status: Mapped[str] = mapped_column(default="requested")
    created_at: Mapped[datetime] = created()


class NegotiationThread(Base):
    __tablename__ = "negotiation_threads"
    id: Mapped[uuid.UUID] = pk()
    rfq_id: Mapped[uuid.UUID | None] = fk("rfqs.id", True)
    quote_id: Mapped[uuid.UUID | None] = fk("rfq_quotes.id", True)
    buyer_org_id: Mapped[uuid.UUID] = fk("organizations.id")
    supplier_org_id: Mapped[uuid.UUID] = fk("organizations.id")
    subject_ar: Mapped[str]
    agreed_amount: Mapped[Decimal | None]
    agreed_qty: Mapped[Decimal | None]
    agreed_unit: Mapped[str | None]
    agreed_lead_time_days: Mapped[int | None]
    payment_terms: Mapped[str | None]
    currency_code: Mapped[str] = mapped_column(String(3), default="EGP")
    status: Mapped[str] = mapped_column(thread_status, default="open")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class NegotiationMessage(Base):
    __tablename__ = "negotiation_messages"
    id: Mapped[uuid.UUID] = pk()
    thread_id: Mapped[uuid.UUID] = fk("negotiation_threads.id")
    sender_user_id: Mapped[uuid.UUID] = fk("profiles.id")
    sender_org_id: Mapped[uuid.UUID | None] = fk("organizations.id", True)
    body: Mapped[str]
    attachment_asset_ids: Mapped[list[uuid.UUID]] = uuid_list()
    created_at: Mapped[datetime] = mapped_column(server_default=text("clock_timestamp()"))


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[uuid.UUID] = pk()
    order_code: Mapped[str] = mapped_column(unique=True)
    buyer_org_id: Mapped[uuid.UUID] = fk("organizations.id")
    supplier_org_id: Mapped[uuid.UUID] = fk("organizations.id")
    quote_id: Mapped[uuid.UUID | None] = fk("rfq_quotes.id", True)
    thread_id: Mapped[uuid.UUID | None] = fk("negotiation_threads.id", True)
    item_summary_ar: Mapped[str]
    quantity: Mapped[Decimal]
    unit: Mapped[str]
    total_amount: Mapped[Decimal]
    currency_code: Mapped[str] = mapped_column(String(3), default="EGP")
    status: Mapped[str] = mapped_column(order_status, default="pending_payment")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = pk()
    recipient_user_id: Mapped[uuid.UUID] = fk("profiles.id")
    organization_id: Mapped[uuid.UUID | None] = fk("organizations.id", True)
    category: Mapped[str]
    title_ar: Mapped[str]
    body_ar: Mapped[str | None]
    is_read: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = created()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[uuid.UUID] = pk()
    actor_user_id: Mapped[uuid.UUID | None] = fk("profiles.id", True)
    action: Mapped[str]
    entity_type: Mapped[str]
    entity_id: Mapped[uuid.UUID | None] = mapped_column(U, nullable=True)
    meta: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    created_at: Mapped[datetime] = created()


class ThreadRead(Base):
    __tablename__ = "thread_reads"
    thread_id: Mapped[uuid.UUID] = mapped_column(U, ForeignKey("negotiation_threads.id"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(U, ForeignKey("profiles.id"), primary_key=True)
    last_read_at: Mapped[datetime] = created()


class SupportRequest(Base):
    __tablename__ = "support_requests"
    id: Mapped[uuid.UUID] = pk()
    topic: Mapped[str]
    name: Mapped[str]
    email: Mapped[str]
    phone: Mapped[str | None]
    message: Mapped[str]
    status: Mapped[str] = mapped_column(default="new")
    created_at: Mapped[datetime] = created()
