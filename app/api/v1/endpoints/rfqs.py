from datetime import date
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy import Text, func, or_, select
from sqlalchemy.orm import Session
from app.core.dependencies import CurrentUser, Page, current_user, paging, seller_user
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.db.session import get_db
from app.models.models import (NegotiationThread, Organization, Rfq, RfqQuote, Sector, StorageAsset)
from app.schemas.schemas import QuoteIn, RfqCreate, RfqPatch
from app.services.assets import require_own_assets
from app.services.trade import create_order
from app.utils.common import get_or_404, next_code, notify, notify_org, ok, paginate, to_dict

router = APIRouter(tags=["RFQs & Quotations"])
OPEN = ("open", "quoted")


def is_owner(user, r: Rfq):
    return r.buyer_user_id == user.id or bool(user.org and r.buyer_org_id == user.org.id)


def _closed(r: Rfq):
    return r.status not in OPEN or bool(r.closing_date and r.closing_date < date.today())


def rfq_view(db, r: Rfq, user):
    d = to_dict(r)
    d["quotes_count"] = db.scalar(select(func.count()).select_from(RfqQuote).where(RfqQuote.rfq_id == r.id))
    qualified = is_owner(user, r) or user.is_admin or bool(user.org and user.org.is_verified)
    if r.nda_required and not qualified:
        d["specs_ar"], d["attachment_asset_ids"] = None, []
    d["is_owner"] = is_owner(user, r)
    d.pop("buyer_user_id")
    d["attachments"] = [{"id": str(a.id), "filename": a.original_filename} for a in
                        (db.get(StorageAsset, i) for i in r.attachment_asset_ids) if a] if qualified or not r.nda_required else []
    return d


def _validate(db, data, user):
    if data.get("sector_id") and not db.get(Sector, data["sector_id"]):
        raise bad_request("القطاع غير موجود")
    for f in ("expected_delivery_date", "closing_date"):
        if data.get(f) and data[f] < date.today():
            raise bad_request("التاريخ يجب ألا يكون في الماضي")
    require_own_assets(db, user, data.get("attachment_asset_ids") or [])


def _complete(r: Rfq):
    if not (r.specs_ar and r.delivery_governorate and r.expected_delivery_date):
        raise bad_request("أكمل المواصفات ومكان وتاريخ التسليم قبل إرسال الطلب")


@router.post("/rfqs", status_code=201)
def create(body: RfqCreate, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    data = body.model_dump()
    _validate(db, data, user)
    data["specs_ar"] = data["specs_ar"] or ""
    data["delivery_governorate"] = data["delivery_governorate"] or ""
    r = Rfq(rfq_code=next_code(db, "rfq_code_seq", "RFQ"), buyer_user_id=user.id,
            buyer_org_id=user.org.id if user.org else None, **data)
    if r.status == "open":
        _complete(r)
    db.add(r)
    db.commit()
    return ok(rfq_view(db, r, user), "تم حفظ الطلب")


@router.get("/rfqs")
def list_rfqs(scope: Literal["mine", "open"] = "mine", sector: str | None = None, status: str | None = None,
              page: Page = Depends(paging), user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    if scope == "mine":
        cond = Rfq.buyer_user_id == user.id
        if user.org:
            cond = or_(cond, Rfq.buyer_org_id == user.org.id)
        s = select(Rfq).where(cond)
        if status:
            s = s.where(Rfq.status.cast(Text) == status)
    else:
        is_seller = user.org and user.org.org_type in ("factory", "supplier")
        if not (is_seller or user.is_admin):
            raise forbidden("متاح للمصانع والموردين")
        s = select(Rfq).where(Rfq.status.in_(OPEN), or_(Rfq.closing_date.is_(None), Rfq.closing_date >= date.today()))
    if sector:
        s = s.where(Rfq.sector_id.in_(select(Sector.id).where(Sector.slug == sector)))
    return paginate(db, s.order_by(Rfq.created_at.desc()), page, lambda r: rfq_view(db, r, user))


def _visible(db, rfq_id, user):
    r = get_or_404(db, Rfq, rfq_id)
    seller = user.org and user.org.org_type in ("factory", "supplier")
    quoted = user.org and db.scalar(select(RfqQuote.id).where(RfqQuote.rfq_id == r.id, RfqQuote.supplier_org_id == user.org.id))
    if not (is_owner(user, r) or user.is_admin or quoted or (seller and r.status in OPEN)):
        raise not_found()
    return r


@router.get("/rfqs/{rfq_id}")
def detail(rfq_id: UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return ok(rfq_view(db, _visible(db, rfq_id, user), user))


def _owned(db, rfq_id, user, lock=False):
    r = get_or_404(db, Rfq, rfq_id, lock)
    if not is_owner(user, r):
        raise forbidden()
    return r


@router.patch("/rfqs/{rfq_id}")
def update(rfq_id: UUID, body: RfqPatch, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    r = _owned(db, rfq_id, user, True)
    if r.status != "draft":
        raise conflict("يمكن تعديل المسودات فقط")
    data = body.model_dump(exclude_unset=True)
    _validate(db, data, user)
    for k, v in data.items():
        setattr(r, k, v)
    db.commit()
    db.refresh(r)
    return ok(rfq_view(db, r, user))


@router.post("/rfqs/{rfq_id}/submit")
def submit(rfq_id: UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    r = _owned(db, rfq_id, user, True)
    if r.status != "draft":
        raise conflict("الطلب ليس مسودة")
    _complete(r)
    r.status = "open"
    db.commit()
    db.refresh(r)
    return ok(rfq_view(db, r, user), "تم إرسال طلب الشراء")


@router.post("/rfqs/{rfq_id}/cancel")
def cancel(rfq_id: UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    r = _owned(db, rfq_id, user, True)
    if r.status not in ("draft", "open", "quoted"):
        raise conflict("لا يمكن إلغاء هذا الطلب")
    r.status = "cancelled"
    db.commit()
    return ok(message="تم إلغاء الطلب")


def quote_view(db, q: RfqQuote):
    o = db.get(Organization, q.supplier_org_id)
    return {**to_dict(q), "supplier": {"id": str(o.id), "name_ar": o.name_ar, "governorate": o.governorate,
                                       "industrial_zone": o.industrial_zone, "is_verified": o.is_verified}}


@router.post("/rfqs/{rfq_id}/quotes", status_code=201)
def submit_quote(rfq_id: UUID, body: QuoteIn, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    """Creates or revises the organisation's single quote on an RFQ."""
    if not user.org.is_verified:
        raise forbidden("تقديم العروض متاح للمنشآت المعتمدة فقط")
    r = get_or_404(db, Rfq, rfq_id, lock=True)
    if is_owner(user, r):
        raise forbidden("لا يمكنك تقديم عرض على طلبك")
    if _closed(r):
        raise conflict("الطلب مغلق ولا يستقبل عروضاً")
    q = db.scalar(select(RfqQuote).where(RfqQuote.rfq_id == r.id, RfqQuote.supplier_org_id == user.org.id))
    if q and q.status in ("accepted", "rejected"):
        raise conflict("تم البت في عرضك بالفعل")
    total = round(body.unit_price * min(body.available_qty, float(r.quantity)), 2)
    if q is None:
        q = RfqQuote(rfq_id=r.id, supplier_org_id=user.org.id)
        db.add(q)
    for k, v in body.model_dump().items():
        setattr(q, k, v)
    q.total_price, q.status, r.status = total, "submitted", "quoted"
    db.flush()
    # a revised offer replaces the terms of any live negotiation about it
    for t in db.scalars(select(NegotiationThread).where(NegotiationThread.quote_id == q.id,
                                                        NegotiationThread.status.not_in(("closed", "converted_to_po")))):
        t.agreed_amount, t.agreed_qty = total, min(body.available_qty, float(r.quantity))
        t.agreed_lead_time_days, t.payment_terms = body.lead_time_days, body.payment_terms
        t.status = "preliminary_agreement"
    notify(db, r.buyer_user_id, "quote", f"تم استلام عرض سعر على {r.rfq_code}", user.org.name_ar, r.buyer_org_id)
    db.commit()
    db.refresh(q)
    return ok(quote_view(db, q), "تم إرسال العرض")


@router.get("/rfqs/{rfq_id}/quotes")
def quotes(rfq_id: UUID, payment_terms: Literal["cash", "net30", "advance"] | None = None,
           sort: Literal["best_value", "price", "lead_time", "newest"] = "best_value",
           user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    r = get_or_404(db, Rfq, rfq_id)
    s = select(RfqQuote).where(RfqQuote.rfq_id == r.id)
    if not (is_owner(user, r) or user.is_admin):
        if not user.org:
            raise forbidden()
        s = s.where(RfqQuote.supplier_org_id == user.org.id)  # competitors never see each other
    rows = db.scalars(s).all()
    summary = {"count": len(rows), "best_unit_price": float(min(q.unit_price for q in rows)) if rows else None,
               "average_lead_time_days": round(sum(q.lead_time_days for q in rows) / len(rows)) if rows else None}
    best_id = None
    if rows:
        lo_p, lo_t = min(q.unit_price for q in rows) or 1, min(q.lead_time_days for q in rows)

        def value(q):  # 70% price, 20% lead time, 10% quantity coverage (higher is better)
            price = float(lo_p) / float(q.unit_price or lo_p)
            return 0.7 * price + 0.2 * lo_t / q.lead_time_days + 0.1 * min(float(q.available_qty / r.quantity), 1)
        best_id = max(rows, key=value).id
        keys = {"best_value": lambda q: -value(q), "price": lambda q: q.unit_price,
                "lead_time": lambda q: q.lead_time_days, "newest": lambda q: -q.created_at.timestamp()}
        rows = sorted(rows, key=keys[sort])
    data = [{**quote_view(db, q), "is_best_value": q.id == best_id} for q in rows
            if not payment_terms or q.payment_terms == payment_terms]
    return ok(data, meta=summary)


@router.get("/quotes")
def my_quotes(direction: Literal["received", "sent"] = "received", page: Page = Depends(paging),
              user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    if direction == "sent":
        if not user.org:
            return ok([])
        s = select(RfqQuote).where(RfqQuote.supplier_org_id == user.org.id)
    else:
        cond = Rfq.buyer_user_id == user.id
        if user.org:
            cond = or_(cond, Rfq.buyer_org_id == user.org.id)
        s = select(RfqQuote).join(Rfq, Rfq.id == RfqQuote.rfq_id).where(cond)

    def view(q):
        r = db.get(Rfq, q.rfq_id)
        return {**quote_view(db, q), "rfq_code": r.rfq_code, "rfq_title_ar": r.title_ar}
    return paginate(db, s.order_by(RfqQuote.created_at.desc()), page, view)


def _decide(db, quote_id, user):
    q = get_or_404(db, RfqQuote, quote_id)
    r = _owned(db, q.rfq_id, user, lock=True)  # RFQ row lock serialises concurrent accepts
    db.refresh(q)
    if q.status not in ("submitted", "negotiating") or r.status not in OPEN:
        raise conflict("لا يمكن تغيير حالة هذا العرض")
    return q, r


def _buyer_org(user):
    if not user.org:
        raise forbidden("سجّل منشأتك أولاً لإصدار أمر شراء أو التفاوض")
    return user.org


@router.post("/quotes/{quote_id}/accept")
def accept(quote_id: UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    q, r = _decide(db, quote_id, user)
    org = _buyer_org(user)
    q.status, r.status = "accepted", "awarded"
    for other in db.scalars(select(RfqQuote).where(RfqQuote.rfq_id == r.id, RfqQuote.id != q.id,
                                                   RfqQuote.status.in_(("submitted", "negotiating")))):
        other.status = "rejected"
        notify_org(db, other.supplier_org_id, "quote", f"لم يتم اختيار عرضك على {r.rfq_code}")
    order = create_order(db, buyer_org_id=org.id, supplier_org_id=q.supplier_org_id, summary=r.title_ar,
                         quantity=min(q.available_qty, r.quantity), unit=r.unit, total=q.total_price,
                         currency=q.currency_code, quote_id=q.id)
    db.commit()
    return ok(to_dict(order), "تم قبول العرض وإصدار أمر الشراء")


@router.post("/quotes/{quote_id}/reject")
def reject(quote_id: UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    q, r = _decide(db, quote_id, user)
    q.status = "rejected"
    notify_org(db, q.supplier_org_id, "quote", f"تم رفض عرضك على {r.rfq_code}")
    db.commit()
    return ok(message="تم رفض العرض")


@router.post("/quotes/{quote_id}/negotiate")
def negotiate(quote_id: UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    q, r = _decide(db, quote_id, user)
    org = _buyer_org(user)
    t = db.scalar(select(NegotiationThread).where(NegotiationThread.quote_id == q.id))
    if not t:
        t = NegotiationThread(rfq_id=r.id, quote_id=q.id, buyer_org_id=org.id, supplier_org_id=q.supplier_org_id,
                              subject_ar=r.title_ar, agreed_amount=q.total_price, agreed_qty=min(q.available_qty, r.quantity),
                              agreed_unit=r.unit, agreed_lead_time_days=q.lead_time_days, payment_terms=q.payment_terms,
                              status="preliminary_agreement")  # the terms are the supplier's own offer
        db.add(t)
    q.status = "negotiating"
    notify_org(db, q.supplier_org_id, "message", f"بدأ المشتري التفاوض على {r.rfq_code}")
    db.commit()
    return ok({"thread_id": str(t.id)})
