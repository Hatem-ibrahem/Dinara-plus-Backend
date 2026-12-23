"""Request bodies. extra='forbid' blocks mass assignment of server-controlled columns."""
from datetime import date
from typing import Annotated, ClassVar, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

Str = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=72)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9 ]{8,20}$")]
Qty = Annotated[float, Field(gt=0, le=1_000_000_000)]
Money = Annotated[float, Field(ge=0, le=100_000_000_000)]
SupplierType = Literal["direct_factory", "oem", "distributor"]
PaymentTerm = Literal["cash", "net30", "advance"]
Unit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Patch(In):
    @model_validator(mode="after")
    def no_nulls_for_required(self):
        # Columns that are NOT NULL may be omitted from a PATCH but never set to null.
        nullable = getattr(type(self), "NULLABLE", set())
        bad = [f for f in self.model_fields_set if getattr(self, f) is None and f not in nullable]
        if bad:
            raise ValueError(f"cannot be null: {', '.join(bad)}")
        return self


# auth
class Register(In):
    account_type: Literal["factory", "supplier", "buyer", "oem", "oem_client"]
    company_name: Str
    contact_name: Str
    email: EmailStr
    phone: Phone
    password: Password
    governorate: Str
    industrial_registry: Str | None = None
    sector_id: UUID | None = None
    accept_terms: Literal[True]

    @model_validator(mode="after")
    def factory_fields(self):
        if self.account_type == "factory" and not (self.industrial_registry and self.sector_id):
            raise ValueError("industrial_registry and sector_id are required for factories")
        return self


class Login(In):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=72)]


class Refresh(In):
    refresh_token: Str


class EmailOnly(In):
    email: EmailStr


class ResetPassword(In):
    access_token: Annotated[str, StringConstraints(min_length=10, max_length=4096)]
    new_password: Password


class ChangePassword(In):
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=72)]
    new_password: Password


class ProfilePatch(Patch):
    NULLABLE: ClassVar[set] = {"phone"}
    full_name: Str | None = None
    phone: Phone | None = None
    preferred_locale: Literal["ar", "en"] | None = None


# organisation
class Activity(In):
    title: Str
    description: Str


class OrgPatch(Patch):
    NULLABLE: ClassVar[set] = {"name_en", "industrial_zone", "address", "phone", "email", "commercial_registry", "industrial_registry",
                "monthly_capacity_text", "moq_summary", "lead_time_summary", "about_ar", "sector_id",
                "working_hours_ar", "cover_asset_id", "response_time_hours"}
    name_ar: Str | None = None
    name_en: Str | None = None
    governorate: Str | None = None
    industrial_zone: Str | None = None
    address: Str | None = None
    phone: Phone | None = None
    email: EmailStr | None = None
    commercial_registry: Str | None = None
    industrial_registry: Str | None = None
    iso_certifications: list[Str] | None = None
    monthly_capacity_text: Str | None = None
    moq_summary: Str | None = None
    lead_time_summary: Str | None = None
    about_ar: Long | None = None
    sector_id: UUID | None = None
    working_hours_ar: Str | None = None
    cover_asset_id: UUID | None = None
    activities: list[Activity] | None = None
    response_time_hours: Annotated[int, Field(ge=0, le=1000)] | None = None


class OrgCreate(In):
    org_type: Literal["factory", "supplier", "buyer", "oem_client"]
    name_ar: Str
    governorate: Str


class Machine(In):
    name_ar: Str
    machine_type: Str
    specs_ar: Str | None = None
    quantity: Annotated[int, Field(ge=1, le=10000)] = 1


class Verification(In):
    document_asset_ids: list[UUID] = Field(min_length=1, max_length=10)


# listings
class Tier(In):
    min_qty: Qty
    max_qty: Qty | None = None
    unit_price: Money | None = None
    is_quote_required: bool = False

    @model_validator(mode="after")
    def check(self):
        if self.max_qty is not None and self.max_qty < self.min_qty:
            raise ValueError("max_qty must be >= min_qty")
        if self.unit_price is None and not self.is_quote_required:
            raise ValueError("unit_price required unless is_quote_required")
        return self


class ListingBase(Patch):
    NULLABLE: ClassVar[set] = {"sku", "description_ar", "available_qty", "indicative_price", "lead_time_days_min", "lead_time_days_max"}
    sku: Str | None = None
    description_ar: Long | None = None
    sale_mode: Literal["all", "b2b_only", "samples_retail"] | None = None
    available_qty: Money | None = None
    indicative_price: Money | None = None
    lead_time_days_min: Annotated[int, Field(ge=0, le=3650)] | None = None
    lead_time_days_max: Annotated[int, Field(ge=0, le=3650)] | None = None
    technical_specs: dict[str, str | float | list[str]] | None = None
    is_ready_to_ship: bool | None = None


class ListingCreate(ListingBase):
    sector_id: UUID
    title_ar: Str
    listing_kind: Literal["finished_product", "raw_material"] = "finished_product"
    unit: Unit = "unit"
    moq: Qty = 1


class ListingPatch(ListingBase):
    sector_id: UUID | None = None
    title_ar: Str | None = None
    listing_kind: Literal["finished_product", "raw_material"] | None = None
    unit: Unit | None = None
    moq: Qty | None = None
    is_active: bool | None = None


class Media(In):
    asset_id: UUID
    sort_order: Annotated[int, Field(ge=0, le=100)] = 0
    is_primary: bool = False


# RFQ
class RfqCreate(In):
    title_ar: Str
    sector_id: UUID
    quantity: Qty
    unit: Unit
    specs_ar: Long | None = None
    preferred_supplier_type: SupplierType = "direct_factory"
    delivery_governorate: Str | None = None
    expected_delivery_date: date | None = None
    closing_date: date | None = None
    nda_required: bool = True
    attachment_asset_ids: list[UUID] = Field(default_factory=list, max_length=10)
    status: Literal["draft", "open"] = "open"


class RfqPatch(Patch):
    NULLABLE: ClassVar[set] = {"expected_delivery_date", "closing_date"}
    title_ar: Str | None = None
    sector_id: UUID | None = None
    quantity: Qty | None = None
    unit: Unit | None = None
    specs_ar: Long | None = None
    preferred_supplier_type: SupplierType | None = None
    delivery_governorate: Str | None = None
    expected_delivery_date: date | None = None
    closing_date: date | None = None
    nda_required: bool | None = None
    attachment_asset_ids: list[UUID] | None = Field(None, max_length=10)


class QuoteIn(In):
    unit_price: Money
    available_qty: Qty
    lead_time_days: Annotated[int, Field(ge=1, le=3650)]
    payment_terms: PaymentTerm
    notes: Long | None = None


# OEM
class OemCreate(In):
    product_name_ar: Str
    sector_id: UUID
    technical_specs_ar: Long
    quantity: Qty
    unit: Unit = "unit"
    expected_delivery_date: date
    required_materials_ar: Long
    prototype_required: bool = False
    nda_required: bool = True
    custom_branding: bool = False
    lab_qc_required: bool = False
    additional_notes_ar: Long | None = None
    target_budget: Money | None = None
    attachment_asset_ids: list[UUID] = Field(default_factory=list, max_length=10)


class OemPatch(Patch):
    NULLABLE: ClassVar[set] = {"additional_notes_ar", "target_budget"}
    product_name_ar: Str | None = None
    sector_id: UUID | None = None
    technical_specs_ar: Long | None = None
    quantity: Qty | None = None
    unit: Unit | None = None
    expected_delivery_date: date | None = None
    required_materials_ar: Long | None = None
    prototype_required: bool | None = None
    nda_required: bool | None = None
    custom_branding: bool | None = None
    lab_qc_required: bool | None = None
    additional_notes_ar: Long | None = None
    target_budget: Money | None = None
    attachment_asset_ids: list[UUID] | None = Field(None, max_length=10)


# capacity and scrap
class CapacityCreate(In):
    sector_id: UUID
    machine_id: UUID | None = None
    line_name_ar: Str
    machine_summary_ar: Str
    capacity_value: Qty
    capacity_unit: Unit
    available_from: date
    available_to: date
    notes_ar: Long | None = None

    @model_validator(mode="after")
    def dates(self):
        if self.available_to < self.available_from:
            raise ValueError("available_to must be after available_from")
        return self


class CapacityPatch(Patch):
    NULLABLE: ClassVar[set] = {"notes_ar", "machine_id"}
    sector_id: UUID | None = None
    machine_id: UUID | None = None
    line_name_ar: Str | None = None
    machine_summary_ar: Str | None = None
    capacity_value: Qty | None = None
    capacity_unit: Unit | None = None
    available_from: date | None = None
    available_to: date | None = None
    notes_ar: Long | None = None
    is_active: bool | None = None


class Booking(In):
    requested_hours_or_qty: Qty
    start_date: date
    end_date: date
    notes: Long | None = None


class BookingStatus(In):
    status: Literal["accepted", "rejected", "cancelled"]


class ScrapCreate(In):
    waste_category: Literal["plastic", "metals", "paper", "wood", "textile", "other"]
    title_ar: Str
    specs_ar: Long
    available_qty: Qty
    unit: Unit = "ton"
    price_per_unit: Money | None = None
    is_negotiable: bool = False
    governorate: Str

    @model_validator(mode="after")
    def price(self):
        if self.price_per_unit is None and not self.is_negotiable:
            raise ValueError("price_per_unit required unless negotiable")
        return self


class ScrapPatch(Patch):
    NULLABLE: ClassVar[set] = {"price_per_unit"}
    title_ar: Str | None = None
    specs_ar: Long | None = None
    available_qty: Qty | None = None
    price_per_unit: Money | None = None
    is_negotiable: bool | None = None
    governorate: Str | None = None
    is_active: bool | None = None


class ScrapOrderIn(In):
    quantity: Qty
    offered_price_per_unit: Money | None = None


class ScrapOrderStatus(In):
    status: Literal["accepted", "rejected", "cancelled", "completed"]


# messaging / orders
class ThreadCreate(In):
    organization_id: UUID
    subject_ar: Str
    message: Long


class MessageIn(In):
    body: Long
    attachment_asset_ids: list[UUID] = Field(default_factory=list, max_length=5)


class Agreement(In):
    agreed_amount: Money
    agreed_qty: Qty
    agreed_unit: Unit
    agreed_lead_time_days: Annotated[int, Field(ge=1, le=3650)]
    payment_terms: Str


class OrderStatus(In):
    status: Literal["in_production", "quality_check", "awaiting_shipment", "shipped", "delivered", "cancelled"]


# files, admin, support
class UploadRequest(In):
    filename: Str
    size: Annotated[int, Field(gt=0, le=26_214_400)]
    purpose: Literal["catalog_image", "rfq_attachment", "oem_attachment", "verification", "message_attachment"]


class UploadComplete(In):
    object_path: Str
    filename: Str
    purpose: Literal["catalog_image", "rfq_attachment", "oem_attachment", "verification", "message_attachment"]


class Review(In):
    review_notes: Long | None = None


class UserPatch(Patch):
    account_status: Literal["active", "pending_verification", "suspended"] | None = None
    role: Literal["buyer", "factory", "supplier", "oem_client", "admin"] | None = None


class OrgModeration(Patch):
    is_featured: bool | None = None
    is_verified: bool | None = None


class Broadcast(In):
    title_ar: Str
    body_ar: Long | None = None
    role: Literal["buyer", "factory", "supplier", "oem_client"] | None = None


class Support(In):
    topic: Literal["contact", "sales", "industrial_consultant"]
    name: Str
    email: EmailStr
    phone: Phone | None = None
    message: Long
