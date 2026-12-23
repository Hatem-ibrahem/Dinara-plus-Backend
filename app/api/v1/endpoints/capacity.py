from datetime import date
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.dependencies import CurrentUser, Page, current_user, paging, seller_user
from app.core.errors import bad_request, conflict, forbidden
from app.db.session import get_db
from app.models.models import CapacityBooking, FactoryMachine, Organization, ProductionCapacity, Sector
from app.schemas.schemas import Booking, BookingStatus, CapacityCreate, CapacityPatch
from app.utils.common import get_or_404, like, notify, notify_org, ok, paginate, to_dict

router = APIRouter(tags=["Production Capacity"])


def view(db, c):
    o, s = db.get(Organization, c.organization_id), db.get(Sector, c.sector_id)
    return {**to_dict(c), "sector": {"slug": s.slug, "name_ar": s.name_ar},
            "organization": {"id": str(o.id), "name_ar": o.name_ar, "governorate": o.governorate,
                             "industrial_zone": o.industrial_zone, "is_verified": o.is_verified}}


@router.get("/capacities")
def list_capacities(sector: str | None = None, governorate: str | None = None,
                    machine: str | None = Query(None, max_length=100), available_on: date | None = None,
                    page: Page = Depends(paging), db: Session = Depends(get_db)):
    s = (select(ProductionCapacity).join(Organization, Organization.id == ProductionCapacity.organization_id)
         .where(ProductionCapacity.is_active, ProductionCapacity.available_to >= date.today()))
    if sector:
        s = s.where(ProductionCapacity.sector_id.in_(select(Sector.id).where(Sector.slug == sector)))
    if governorate:
        s = s.where(Organization.governorate == governorate)
    if machine:
        s = s.where(ProductionCapacity.machine_summary_ar.ilike(like(machine)))
    if available_on:
        s = s.where(ProductionCapacity.available_from <= available_on, ProductionCapacity.available_to >= available_on)
    return paginate(db, s.order_by(ProductionCapacity.available_from, ProductionCapacity.id), page, lambda c: view(db, c))


@router.get("/capacities/stats")
def stats(db: Session = Depends(get_db)):
    active = (ProductionCapacity.is_active, ProductionCapacity.available_to >= date.today())
    total = db.scalar(select(func.count()).select_from(ProductionCapacity).where(*active))
    verified = db.scalar(select(func.count()).select_from(ProductionCapacity).join(
        Organization, Organization.id == ProductionCapacity.organization_id).where(*active, Organization.is_verified))
    units = db.execute(select(ProductionCapacity.capacity_unit, func.sum(ProductionCapacity.capacity_value))
                       .where(*active).group_by(ProductionCapacity.capacity_unit)).all()
    return ok({"lines": total, "verified_percent": round(100 * verified / total) if total else 0,
               "totals_by_unit": {u: float(v) for u, v in units}})


def _check(db, user, data):
    if data.get("sector_id") and not db.get(Sector, data["sector_id"]):
        raise bad_request("القطاع غير موجود")
    if data.get("machine_id"):
        m = db.get(FactoryMachine, data["machine_id"])
        if not m or m.organization_id != user.org.id:
            raise forbidden("الماكينة لا تخص منشأتك")


@router.post("/capacities", status_code=201)
def create(body: CapacityCreate, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    data = body.model_dump()
    _check(db, user, data)
    c = ProductionCapacity(organization_id=user.org.id, **data)
    db.add(c)
    db.commit()
    return ok(view(db, c), "تمت إضافة الطاقة الإنتاجية")


def _own(db, user, cid):
    c = get_or_404(db, ProductionCapacity, cid)
    if c.organization_id != user.org.id:
        raise forbidden()
    return c


@router.patch("/capacities/{capacity_id}")
def update(capacity_id: UUID, body: CapacityPatch, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    c = _own(db, user, capacity_id)
    data = body.model_dump(exclude_unset=True)
    _check(db, user, data)
    for k, v in data.items():
        setattr(c, k, v)
    if c.available_to < c.available_from:
        raise bad_request("تاريخ النهاية قبل البداية")
    db.commit()
    db.refresh(c)
    return ok(view(db, c))


@router.delete("/capacities/{capacity_id}")
def remove(capacity_id: UUID, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    _own(db, user, capacity_id).is_active = False
    db.commit()
    return ok(message="تم الإيقاف")


@router.post("/capacities/{capacity_id}/bookings", status_code=201)
def book(capacity_id: UUID, body: Booking, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    c = get_or_404(db, ProductionCapacity, capacity_id)
    if not c.is_active:
        raise conflict("الخط غير متاح")
    if user.org and user.org.id == c.organization_id:
        raise forbidden("لا يمكنك حجز خطك")
    if not (c.available_from <= body.start_date <= body.end_date <= c.available_to) or body.start_date < date.today():
        raise bad_request("التواريخ خارج فترة الإتاحة")
    if body.requested_hours_or_qty > float(c.capacity_value) * max(1, ((body.end_date - body.start_date).days + 1)):
        raise bad_request("الكمية المطلوبة تتجاوز الطاقة المتاحة")
    b = CapacityBooking(capacity_id=c.id, requester_user_id=user.id,
                        requester_org_id=user.org.id if user.org else None, **body.model_dump())
    db.add(b)
    notify_org(db, c.organization_id, "booking", "طلب حجز طاقة إنتاجية", c.line_name_ar)
    db.commit()
    return ok(to_dict(b), "تم إرسال طلب الحجز")


@router.get("/bookings")
def bookings(direction: Literal["sent", "incoming"] = "sent", page: Page = Depends(paging),
             user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    if direction == "sent":
        s = select(CapacityBooking).where(CapacityBooking.requester_user_id == user.id)
    else:
        s = select(CapacityBooking).join(ProductionCapacity, ProductionCapacity.id == CapacityBooking.capacity_id).where(
            ProductionCapacity.organization_id == (user.org.id if user.org else None))
    return paginate(db, s.order_by(CapacityBooking.created_at.desc()), page, to_dict)


@router.patch("/bookings/{booking_id}")
def booking_status(booking_id: UUID, body: BookingStatus, user: CurrentUser = Depends(current_user),
                   db: Session = Depends(get_db)):
    b = get_or_404(db, CapacityBooking, booking_id, lock=True)
    c = db.get(ProductionCapacity, b.capacity_id)
    provider = bool(user.org and c.organization_id == user.org.id)
    if body.status == "cancelled":
        if b.requester_user_id != user.id or b.status not in ("pending", "accepted"):
            raise forbidden()
    elif not provider or b.status != "pending":
        raise forbidden()
    b.status = body.status
    if provider:
        notify(db, b.requester_user_id, "booking", f"تحديث طلب الحجز: {body.status}", c.line_name_ar)
    db.commit()
    return ok(to_dict(b))
