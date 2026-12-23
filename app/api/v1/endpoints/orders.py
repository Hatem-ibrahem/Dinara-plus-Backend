from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from app.core.dependencies import CurrentUser, Page, current_user, org_user, paging
from app.core.errors import forbidden, not_found
from app.db.session import get_db
from app.models.models import Notification, Order, Organization, Rfq, RfqQuote
from app.schemas.schemas import OrderStatus
from app.api.v1.endpoints.messages import mine as my_threads, unread_threads_condition
from app.models.models import NegotiationThread
from app.utils.common import get_or_404, notify_org, ok, paginate, to_dict

router = APIRouter(tags=["Orders & Dashboard"])
ACTIVE = ("pending_payment", "in_production", "quality_check", "awaiting_shipment", "shipped")
# Payment happens outside the platform: the supplier confirms it by starting production.
SUPPLIER_FLOW = {"pending_payment": ("in_production",), "in_production": ("quality_check",),
                 "quality_check": ("awaiting_shipment", "in_production"), "awaiting_shipment": ("shipped",)}


def view(db, o):
    return {**to_dict(o), "buyer_name_ar": db.get(Organization, o.buyer_org_id).name_ar,
            "supplier_name_ar": db.get(Organization, o.supplier_org_id).name_ar}


def side(mode, org_id):
    return (Order.buyer_org_id if mode == "buyer" else Order.supplier_org_id) == org_id


@router.get("/orders")
def orders(mode: Literal["buyer", "factory"] = "buyer", active: bool = False, page: Page = Depends(paging),
           user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    s = select(Order).where(side(mode, user.org.id))
    if active:
        s = s.where(Order.status.in_(ACTIVE))
    return paginate(db, s.order_by(Order.created_at.desc()), page, lambda o: view(db, o))


def _order(db, oid, user, lock=False):
    o = get_or_404(db, Order, oid, lock)
    if user.org.id not in (o.buyer_org_id, o.supplier_org_id):
        raise not_found()
    return o


@router.get("/orders/{order_id}")
def detail(order_id: UUID, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    return ok(view(db, _order(db, order_id, user)))


@router.patch("/orders/{order_id}/status")
def status(order_id: UUID, body: OrderStatus, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    o = _order(db, order_id, user, lock=True)
    supplier, new = o.supplier_org_id == user.org.id, body.status
    allowed = (new in SUPPLIER_FLOW.get(o.status, ()) and supplier) or \
              (new == "delivered" and o.status == "shipped" and not supplier) or \
              (new == "cancelled" and o.status == "pending_payment")
    if not allowed:
        raise forbidden("انتقال الحالة غير مسموح")
    o.status = new
    notify_org(db, o.buyer_org_id if supplier else o.supplier_org_id, "order", f"تحديث حالة {o.order_code}: {new}")
    db.commit()
    db.refresh(o)
    return ok(view(db, o))


@router.get("/dashboard")
def dashboard(mode: Literal["buyer", "factory"] = "buyer", user: CurrentUser = Depends(current_user),
              db: Session = Depends(get_db)):
    org_id = user.org.id if user.org else None

    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0
    week = datetime.now(timezone.utc) - timedelta(days=7)
    rfq_mine = or_(Rfq.buyer_user_id == user.id, Rfq.buyer_org_id == org_id) if org_id else Rfq.buyer_user_id == user.id
    received = select(RfqQuote).join(Rfq, Rfq.id == RfqQuote.rfq_id).where(rfq_mine)
    total_orders = count(Order, side(mode, org_id), Order.status != "cancelled") if org_id else 0
    delivered = count(Order, side(mode, org_id), Order.status == "delivered") if org_id else 0
    rows = db.scalars(select(Order).where(side(mode, org_id), Order.status.in_(ACTIVE))
                      .order_by(Order.created_at.desc()).limit(5)).all() if org_id else []
    quotes = []
    for q in db.scalars(received.where(RfqQuote.status.in_(("submitted", "negotiating")))
                        .order_by(RfqQuote.created_at.desc()).limit(5)):
        r = db.get(Rfq, q.rfq_id)
        quotes.append({**to_dict(q), "rfq_code": r.rfq_code, "rfq_title_ar": r.title_ar,
                       "supplier_name_ar": db.get(Organization, q.supplier_org_id).name_ar})
    return ok({
        "active_orders": count(Order, side(mode, org_id), Order.status.in_(ACTIVE)) if org_id else 0,
        "active_orders_this_week": count(Order, side(mode, org_id), Order.status.in_(ACTIVE), Order.created_at >= week) if org_id else 0,
        "quotes_received": count(received.subquery()),
        "quotes_awaiting_review": count(received.where(RfqQuote.status == "submitted").subquery()),
        "rfqs_sent": count(Rfq, rfq_mine, Rfq.status != "draft"),
        "completion_percent": round(100 * delivered / total_orders) if total_orders else 0,
        "unread_threads": count(NegotiationThread, my_threads(org_id), unread_threads_condition(user)) if org_id else 0,
        "unread_notifications": count(Notification, Notification.recipient_user_id == user.id, ~Notification.is_read),
        "orders": [view(db, o) for o in rows], "quotes": quotes,
        "activity": [to_dict(n) for n in db.scalars(select(Notification).where(Notification.recipient_user_id == user.id)
                                                   .order_by(Notification.created_at.desc()).limit(5))],
    })
