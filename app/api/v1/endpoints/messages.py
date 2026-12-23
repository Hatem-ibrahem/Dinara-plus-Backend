from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, aliased
from app.core.dependencies import CurrentUser, Page, org_user, paging
from app.core.errors import conflict, forbidden, not_found
from app.db.session import get_db
from app.models.models import (NegotiationMessage, NegotiationThread, Organization, Rfq, StorageAsset, ThreadRead)
from app.schemas.schemas import Agreement, MessageIn, ThreadCreate
from app.services.assets import require_own_assets
from app.services.trade import create_order
from app.utils.common import get_or_404, like, notify_org, ok, paginate, to_dict

router = APIRouter(prefix="/threads", tags=["Messages & Negotiation"])


def mine(org_id):
    return or_(NegotiationThread.buyer_org_id == org_id, NegotiationThread.supplier_org_id == org_id)


def _thread(db, tid, user, lock=False):
    t = get_or_404(db, NegotiationThread, tid, lock)
    if user.org.id not in (t.buyer_org_id, t.supplier_org_id):
        raise not_found()
    return t


def unread(db, t, user):
    read = db.get(ThreadRead, (t.id, user.id))
    s = select(func.count()).select_from(NegotiationMessage).where(
        NegotiationMessage.thread_id == t.id, NegotiationMessage.sender_org_id != user.org.id)
    if read:
        s = s.where(NegotiationMessage.created_at > read.last_read_at)
    return db.scalar(s)


def mark_read(db, t, user):
    read = db.get(ThreadRead, (t.id, user.id))
    now = db.scalar(select(func.clock_timestamp()))
    if read:
        read.last_read_at = now
    else:
        db.add(ThreadRead(thread_id=t.id, user_id=user.id, last_read_at=now))


def view(db, t, user):
    other = db.get(Organization, t.supplier_org_id if t.buyer_org_id == user.org.id else t.buyer_org_id)
    last = db.scalar(select(NegotiationMessage).where(NegotiationMessage.thread_id == t.id)
                     .order_by(NegotiationMessage.created_at.desc()).limit(1))
    rfq = db.get(Rfq, t.rfq_id) if t.rfq_id else None
    return {**to_dict(t), "my_side": "buyer" if t.buyer_org_id == user.org.id else "supplier",
            "counterparty": {"id": str(other.id), "name_ar": other.name_ar, "is_verified": other.is_verified,
                             "phone": other.phone, "industrial_zone": other.industrial_zone},
            "rfq_code": rfq.rfq_code if rfq else None, "unread_count": unread(db, t, user),
            "last_message": {"body": last.body[:200], "created_at": last.created_at.isoformat()} if last else None}


def unread_threads_condition(user):
    m, r = aliased(NegotiationMessage), aliased(ThreadRead)
    return exists().where(m.thread_id == NegotiationThread.id, m.sender_org_id != user.org.id,
                          ~exists().where(r.thread_id == m.thread_id, r.user_id == user.id, r.last_read_at >= m.created_at))


@router.get("")
def threads(tab: Literal["all", "negotiating", "unread"] = "all",
            status: Literal["open", "negotiating", "preliminary_agreement", "converted_to_po", "closed"] | None = None,
            q: str | None = Query(None, max_length=100), page: Page = Depends(paging),
            user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    s = select(NegotiationThread).where(mine(user.org.id))
    if tab == "negotiating":
        s = s.where(NegotiationThread.status.in_(("negotiating", "preliminary_agreement")))
    if tab == "unread":
        s = s.where(unread_threads_condition(user))
    if status:
        s = s.where(NegotiationThread.status == status)
    if q:
        s = s.where(or_(NegotiationThread.subject_ar.ilike(like(q)), exists().where(
            Organization.id.in_((NegotiationThread.buyer_org_id, NegotiationThread.supplier_org_id)),
            Organization.id != user.org.id, Organization.name_ar.ilike(like(q)))))
    return paginate(db, s.order_by(NegotiationThread.updated_at.desc()), page, lambda t: view(db, t, user))


@router.post("", status_code=201)
def create(body: ThreadCreate, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    """The caller is the buyer side; the target is a factory or supplier."""
    other = get_or_404(db, Organization, body.organization_id)
    if other.id == user.org.id or other.org_type not in ("factory", "supplier"):
        raise forbidden("لا يمكن بدء محادثة مع هذه المنشأة")
    t = NegotiationThread(buyer_org_id=user.org.id, supplier_org_id=other.id, subject_ar=body.subject_ar)
    db.add(t)
    db.flush()
    db.add(NegotiationMessage(thread_id=t.id, sender_user_id=user.id, sender_org_id=user.org.id, body=body.message))
    notify_org(db, other.id, "message", f"رسالة جديدة من {user.org.name_ar}", body.subject_ar)
    db.commit()
    return ok(view(db, t, user))


@router.get("/{thread_id}")
def detail(thread_id: UUID, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    t = _thread(db, thread_id, user)
    rows = db.scalars(select(NegotiationMessage).where(NegotiationMessage.thread_id == t.id)
                      .order_by(NegotiationMessage.created_at.desc()).limit(200)).all()[::-1]
    messages, files = [], []
    for m in rows:
        attachments = [{"id": str(a.id), "filename": a.original_filename, "size": a.file_size_bytes, "mime_type": a.mime_type}
                       for a in (db.get(StorageAsset, i) for i in m.attachment_asset_ids) if a]
        files += attachments
        messages.append({**to_dict(m), "is_mine": m.sender_org_id == user.org.id, "attachments": attachments})
    mark_read(db, t, user)
    db.commit()
    return ok({**view(db, t, user), "messages": messages, "files": files})


@router.post("/{thread_id}/messages", status_code=201)
def send(thread_id: UUID, body: MessageIn, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    t = _thread(db, thread_id, user)
    if t.status == "closed":
        raise conflict("المحادثة مغلقة")
    require_own_assets(db, user, body.attachment_asset_ids)
    m = NegotiationMessage(thread_id=t.id, sender_user_id=user.id, sender_org_id=user.org.id, **body.model_dump())
    db.add(m)
    t.updated_at = func.now()
    other = t.supplier_org_id if t.buyer_org_id == user.org.id else t.buyer_org_id
    notify_org(db, other, "message", f"رسالة جديدة من {user.org.name_ar}", body.body[:100])
    db.commit()
    db.refresh(m)
    return ok(to_dict(m))


def _active(t):
    if t.status in ("closed", "converted_to_po"):
        raise conflict("انتهى التفاوض في هذه المحادثة")


@router.put("/{thread_id}/agreement")
def agreement(thread_id: UUID, body: Agreement, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    """Terms set by the supplier are ready to approve; terms set by the buyer wait for the supplier."""
    t = _thread(db, thread_id, user, lock=True)
    _active(t)
    for k, v in body.model_dump().items():
        setattr(t, k, v)
    supplier = t.supplier_org_id == user.org.id
    t.status = "preliminary_agreement" if supplier else "negotiating"
    notify_org(db, t.buyer_org_id if supplier else t.supplier_org_id, "message", "تم تحديث شروط الاتفاق", t.subject_ar)
    db.commit()
    db.refresh(t)
    return ok(view(db, t, user))


@router.post("/{thread_id}/agreement/confirm")
def confirm(thread_id: UUID, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    t = _thread(db, thread_id, user, lock=True)
    _active(t)
    if t.supplier_org_id != user.org.id or t.agreed_amount is None:
        raise forbidden("المورد فقط يؤكد شروطاً محددة")
    t.status = "preliminary_agreement"
    notify_org(db, t.buyer_org_id, "message", "المورد أكد الاتفاق", t.subject_ar)
    db.commit()
    db.refresh(t)
    return ok(view(db, t, user))


@router.post("/{thread_id}/purchase-order", status_code=201)
def purchase_order(thread_id: UUID, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    t = _thread(db, thread_id, user, lock=True)
    _active(t)
    if t.buyer_org_id != user.org.id:
        raise forbidden("المشتري فقط يصدر أمر الشراء")
    if t.status != "preliminary_agreement" or t.agreed_amount is None:
        raise conflict("يلزم تأكيد المورد للشروط أولاً")
    if t.quote_id:
        from app.models.models import RfqQuote
        rfq = db.get(Rfq, t.rfq_id, with_for_update=True, populate_existing=True)
        if not rfq or rfq.status not in ("open", "quoted"):
            raise conflict("تم إغلاق طلب الشراء المرتبط")
        quote = db.get(RfqQuote, t.quote_id, populate_existing=True)
        if quote.status not in ("submitted", "negotiating"):
            raise conflict("العرض المرتبط لم يعد متاحاً")
        rfq.status = "awarded"
        for q in db.scalars(select(RfqQuote).where(RfqQuote.rfq_id == rfq.id, RfqQuote.status.in_(("submitted", "negotiating")))):
            q.status = "accepted" if q.id == t.quote_id else "rejected"
    order = create_order(db, buyer_org_id=t.buyer_org_id, supplier_org_id=t.supplier_org_id, summary=t.subject_ar,
                         quantity=t.agreed_qty, unit=t.agreed_unit, total=t.agreed_amount, currency=t.currency_code,
                         quote_id=t.quote_id, thread_id=t.id)
    t.status = "converted_to_po"
    db.commit()
    return ok(to_dict(order), "تم إصدار أمر الشراء")


@router.post("/{thread_id}/close")
def close(thread_id: UUID, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    t = _thread(db, thread_id, user, lock=True)
    _active(t)
    t.status = "closed"
    db.commit()
    return ok(message="تم إغلاق التفاوض")
