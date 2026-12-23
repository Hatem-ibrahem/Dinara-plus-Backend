from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.dependencies import CurrentUser, Page, current_user, paging, seller_user
from app.core.errors import bad_request, conflict, forbidden
from app.db.session import get_db
from app.models.models import Organization, ScrapListing, ScrapOrder
from app.schemas.schemas import ScrapCreate, ScrapOrderIn, ScrapOrderStatus, ScrapPatch
from app.utils.common import get_or_404, notify, notify_org, ok, paginate, to_dict

router = APIRouter(tags=["Industrial Waste"])


def view(db, s):
    o = db.get(Organization, s.organization_id)
    return {**to_dict(s), "organization": {"id": str(o.id), "name_ar": o.name_ar, "industrial_zone": o.industrial_zone}}


@router.get("/scrap")
def list_scrap(category: str | None = None, governorate: str | None = None, min_price: float | None = Query(None, ge=0),
               max_price: float | None = Query(None, ge=0), negotiable: bool | None = None,
               page: Page = Depends(paging), db: Session = Depends(get_db)):
    s = select(ScrapListing).where(ScrapListing.is_active)
    if category:
        s = s.where(ScrapListing.waste_category == category)
    if governorate:
        s = s.where(ScrapListing.governorate == governorate)
    if min_price is not None:
        s = s.where(ScrapListing.price_per_unit >= min_price)
    if max_price is not None:
        s = s.where(ScrapListing.price_per_unit <= max_price)
    if negotiable is not None:
        s = s.where(ScrapListing.is_negotiable == negotiable)
    return paginate(db, s.order_by(ScrapListing.created_at.desc(), ScrapListing.id), page, lambda x: view(db, x))


@router.post("/scrap", status_code=201)
def create(body: ScrapCreate, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    s = ScrapListing(organization_id=user.org.id, **body.model_dump())
    db.add(s)
    db.commit()
    return ok(view(db, s), "تمت إضافة المخلفات")


def _own(db, user, sid):
    s = get_or_404(db, ScrapListing, sid)
    if s.organization_id != user.org.id:
        raise forbidden()
    return s


@router.patch("/scrap/{scrap_id}")
def update(scrap_id: UUID, body: ScrapPatch, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    s = _own(db, user, scrap_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(s, k, v)
    if s.price_per_unit is None and not s.is_negotiable:
        raise bad_request("حدد السعر أو اجعله قابلاً للتفاوض")
    db.commit()
    db.refresh(s)
    return ok(view(db, s))


@router.delete("/scrap/{scrap_id}")
def remove(scrap_id: UUID, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    _own(db, user, scrap_id).is_active = False
    db.commit()
    return ok(message="تم الإيقاف")


@router.post("/scrap/{scrap_id}/orders", status_code=201)
def order(scrap_id: UUID, body: ScrapOrderIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    s = get_or_404(db, ScrapListing, scrap_id)
    if not s.is_active:
        raise conflict("العرض غير متاح")
    if user.org and user.org.id == s.organization_id:
        raise forbidden("لا يمكنك شراء عرضك")
    if body.quantity > float(s.available_qty):
        raise bad_request("الكمية أكبر من المتاح")
    if body.offered_price_per_unit is not None and not s.is_negotiable:
        raise bad_request("السعر غير قابل للتفاوض")
    o = ScrapOrder(scrap_listing_id=s.id, buyer_user_id=user.id, buyer_org_id=user.org.id if user.org else None,
                   quantity=body.quantity, offered_price_per_unit=body.offered_price_per_unit or s.price_per_unit)
    db.add(o)
    notify_org(db, s.organization_id, "scrap", "طلب شراء مخلفات", s.title_ar)
    db.commit()
    return ok(to_dict(o), "تم إرسال طلب الشراء")


@router.get("/scrap-orders")
def orders(direction: Literal["sent", "incoming"] = "sent", page: Page = Depends(paging),
           user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    if direction == "sent":
        s = select(ScrapOrder).where(ScrapOrder.buyer_user_id == user.id)
    else:
        s = select(ScrapOrder).join(ScrapListing, ScrapListing.id == ScrapOrder.scrap_listing_id).where(
            ScrapListing.organization_id == (user.org.id if user.org else None))
    return paginate(db, s.order_by(ScrapOrder.created_at.desc()), page, to_dict)


@router.patch("/scrap-orders/{order_id}")
def status(order_id: UUID, body: ScrapOrderStatus, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    o = get_or_404(db, ScrapOrder, order_id, lock=True)
    s = get_or_404(db, ScrapListing, o.scrap_listing_id, lock=True)
    seller = bool(user.org and s.organization_id == user.org.id)
    new = body.status
    if new == "cancelled":
        if o.buyer_user_id != user.id or o.status != "requested":
            raise forbidden()
    elif not seller or (o.status, new) not in {("requested", "accepted"), ("requested", "rejected"), ("accepted", "completed")}:
        raise forbidden()
    if new == "accepted":
        if o.quantity > s.available_qty:
            raise conflict("الكمية المتاحة لم تعد كافية")
        # available_qty has a CHECK (> 0): a sold-out listing is deactivated instead of zeroed
        if o.quantity == s.available_qty:
            s.is_active = False
        else:
            s.available_qty -= o.quantity
    o.status = new
    if seller:
        notify(db, o.buyer_user_id, "scrap", f"تحديث طلب المخلفات: {new}", s.title_ar)
    db.commit()
    return ok(to_dict(o))
