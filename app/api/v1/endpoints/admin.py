import csv
import io
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import Text, func, or_, select
from sqlalchemy.orm import Session
from app.core.dependencies import CurrentUser, Page, admin_user, paging
from app.core.errors import conflict, forbidden
from app.db.session import get_db
from app.models.models import (AuditLog, FactoryVerification, Listing, OemRequest, Order, Organization, Profile, Rfq,
                               ScrapListing, StorageAsset, SupportRequest)
from app.schemas.schemas import Broadcast, OrgModeration, Review, UserPatch
from app.utils.common import audit, get_or_404, like, notify, notify_org, ok, paginate, to_dict

router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(admin_user)])


def overview_data(db):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where))

    def pct(part, whole):
        return round(100 * part / whole) if whole else 0
    review_secs = db.scalar(select(func.avg(func.extract("epoch", FactoryVerification.reviewed_at - FactoryVerification.submitted_at))))
    gmv = db.execute(select(Order.currency_code, func.sum(Order.total_amount)).where(Order.status != "cancelled")
                     .group_by(Order.currency_code)).all()
    return {"factories": count(Organization, Organization.org_type == "factory"), "users": count(Profile),
            "pending_verifications": count(FactoryVerification, FactoryVerification.status == "pending"),
            "active_listings": count(Listing, Listing.is_active),
            "open_rfqs": count(Rfq, Rfq.status.in_(("open", "quoted"))),
            "open_oem_requests": count(OemRequest, OemRequest.status == "open"),
            "rfq_completion_percent": pct(count(Rfq, Rfq.status.in_(("awarded", "closed"))), count(Rfq, Rfq.status != "draft")),
            "oem_active_percent": pct(count(OemRequest, OemRequest.status == "open"), count(OemRequest)),
            "factory_verification_percent": pct(count(Organization, Organization.org_type == "factory", Organization.is_verified),
                                               count(Organization, Organization.org_type == "factory")),
            "average_verification_hours": round(float(review_secs) / 3600, 1) if review_secs else None,
            "order_value_by_currency": {c: float(v) for c, v in gmv}}


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    return ok(overview_data(db))


@router.get("/verifications")
def verifications(status: Literal["pending", "approved", "rejected", "needs_revision"] = "pending",
                  page: Page = Depends(paging), db: Session = Depends(get_db)):
    def view(v):
        o = db.get(Organization, v.organization_id)
        docs = [to_dict(a) for a in (db.get(StorageAsset, i) for i in v.document_asset_ids) if a]
        return {**to_dict(v), "organization": to_dict(o), "documents": docs}
    s = select(FactoryVerification).where(FactoryVerification.status == status).order_by(FactoryVerification.submitted_at.desc())
    return paginate(db, s, page, view)


@router.post("/verifications/{verification_id}/{decision}")
def decide(verification_id: UUID, decision: Literal["approve", "reject", "needs-revision"], body: Review,
           user: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    v = get_or_404(db, FactoryVerification, verification_id, lock=True)
    if v.status != "pending":
        raise conflict("تمت مراجعة هذا الطلب")
    v.status = {"approve": "approved", "reject": "rejected", "needs-revision": "needs_revision"}[decision]
    v.reviewer_id, v.review_notes, v.reviewed_at = user.id, body.review_notes, datetime.now(timezone.utc)
    if v.status == "approved":
        db.get(Organization, v.organization_id).is_verified = True
    notify_org(db, v.organization_id, "verification", f"نتيجة طلب التوثيق: {v.status}", body.review_notes)
    audit(db, user.id, f"verification.{v.status}", "factory_verification", v.id)
    db.commit()
    return ok({"id": str(v.id), "status": v.status})


@router.get("/users")
def users(q: str | None = Query(None, max_length=100), role: str | None = None, page: Page = Depends(paging),
          db: Session = Depends(get_db)):
    s = select(Profile)
    if q:
        s = s.where(or_(Profile.full_name.ilike(like(q)), Profile.email.ilike(like(q))))
    if role:
        s = s.where(Profile.role.cast(Text) == role)
    return paginate(db, s.order_by(Profile.created_at.desc()), page, to_dict)


@router.patch("/users/{user_id}")
def patch_user(user_id: UUID, body: UserPatch, user: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    if user_id == user.id:
        raise forbidden("لا يمكنك تعديل صلاحيات حسابك")
    p = get_or_404(db, Profile, user_id)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(p, k, v)
    audit(db, user.id, "user.update", "profile", p.id, **data)
    db.commit()
    db.refresh(p)
    return ok(to_dict(p))


@router.get("/organizations")
def organizations(q: str | None = Query(None, max_length=100), page: Page = Depends(paging), db: Session = Depends(get_db)):
    s = select(Organization)
    if q:
        s = s.where(Organization.name_ar.ilike(like(q)))
    return paginate(db, s.order_by(Organization.created_at.desc()), page, to_dict)


@router.patch("/organizations/{org_id}")
def patch_org(org_id: UUID, body: OrgModeration, user: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    o = get_or_404(db, Organization, org_id)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(o, k, v)
    audit(db, user.id, "organization.moderate", "organization", o.id, **data)
    db.commit()
    db.refresh(o)
    return ok(to_dict(o))


@router.get("/content/{kind}")
def content(kind: Literal["listings", "scrap", "rfqs", "oem", "orders", "support", "activity"],
            page: Page = Depends(paging), db: Session = Depends(get_db)):
    model = {"listings": Listing, "scrap": ScrapListing, "rfqs": Rfq, "oem": OemRequest, "orders": Order,
             "support": SupportRequest, "activity": AuditLog}[kind]
    return paginate(db, select(model).order_by(model.created_at.desc()), page, to_dict)


@router.post("/content/{kind}/{item_id}/deactivate")
def deactivate(kind: Literal["listings", "scrap"], item_id: UUID, user: CurrentUser = Depends(admin_user),
               db: Session = Depends(get_db)):
    item = get_or_404(db, Listing if kind == "listings" else ScrapListing, item_id)
    item.is_active = False
    audit(db, user.id, f"{kind}.deactivate", kind, item.id)
    db.commit()
    return ok(message="تم الإيقاف")


@router.post("/notifications", status_code=201)
def broadcast(body: Broadcast, user: CurrentUser = Depends(admin_user), db: Session = Depends(get_db)):
    s = select(Profile.id).where(Profile.account_status == "active")
    if body.role:
        s = s.where(Profile.role == body.role)
    ids = db.scalars(s).all()
    for uid in ids:
        notify(db, uid, "admin", body.title_ar, body.body_ar)
    audit(db, user.id, "notification.broadcast", "notification", recipients=len(ids))
    db.commit()
    return ok({"recipients": len(ids)})


@router.get("/reports/export")
def export(db: Session = Depends(get_db)):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["metric", "value"])
    for k, v in overview_data(db).items():
        w.writerow([k, v])
    # BOM so Excel opens Arabic text correctly
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="dinara-report.csv"'})
