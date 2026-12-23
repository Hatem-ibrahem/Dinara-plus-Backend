from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.core.dependencies import CurrentUser, Page, current_user, org_user, paging
from app.core.errors import bad_request, conflict, not_found
from app.db.session import get_db
from app.models.models import (FactoryMachine, NegotiationMessage, NegotiationThread, OemFactoryMatch, OemRequest,
                               Organization, Sector)
from app.schemas.schemas import OemCreate, OemPatch
from app.services.assets import require_own_assets
from app.services.matching import run_matching
from app.utils.common import get_or_404, next_code, notify_org, ok, paginate, to_dict

router = APIRouter(prefix="/oem-requests", tags=["Contract Manufacturing"])


def _owned(db, rid, user):
    r = get_or_404(db, OemRequest, rid)
    if not (r.requester_user_id == user.id or user.is_admin or (user.org and r.requester_org_id == user.org.id)):
        raise not_found()
    return r


def _validate(db, data, user):
    if data.get("sector_id") and not db.get(Sector, data["sector_id"]):
        raise bad_request("القطاع غير موجود")
    if data.get("expected_delivery_date") and data["expected_delivery_date"] < date.today():
        raise bad_request("التاريخ يجب ألا يكون في الماضي")
    require_own_assets(db, user, data.get("attachment_asset_ids") or [])


@router.post("", status_code=201)
def create(body: OemCreate, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    data = body.model_dump()
    _validate(db, data, user)
    r = OemRequest(request_code=next_code(db, "rfq_code_seq", "OEM"), requester_user_id=user.id,
                   requester_org_id=user.org.id if user.org else None, **data)
    db.add(r)
    db.flush()
    n = run_matching(db, r)
    db.commit()
    return ok({**to_dict(r), "matches_count": n}, "تم إرسال طلب التصنيع")


@router.get("")
def mine(page: Page = Depends(paging), user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    cond = OemRequest.requester_user_id == user.id
    if user.org:
        cond = or_(cond, OemRequest.requester_org_id == user.org.id)
    return paginate(db, select(OemRequest).where(cond).order_by(OemRequest.created_at.desc()), page, to_dict)


@router.get("/{request_id}")
def detail(request_id: UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return ok(to_dict(_owned(db, request_id, user)))


@router.patch("/{request_id}")
def update(request_id: UUID, body: OemPatch, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    r = _owned(db, request_id, user)
    if r.status not in ("draft", "open"):
        raise conflict("لا يمكن تعديل هذا الطلب")
    data = body.model_dump(exclude_unset=True)
    _validate(db, data, user)
    for k, v in data.items():
        setattr(r, k, v)
    db.flush()
    n = run_matching(db, r)
    db.commit()
    db.refresh(r)
    return ok({**to_dict(r), "matches_count": n})


@router.get("/{request_id}/matches")
def matches(request_id: UUID, zone: str | None = Query(None), user: CurrentUser = Depends(current_user),
            db: Session = Depends(get_db)):
    r = _owned(db, request_id, user)
    s = (select(OemFactoryMatch, Organization).join(Organization, Organization.id == OemFactoryMatch.factory_org_id)
         .where(OemFactoryMatch.oem_request_id == r.id).order_by(OemFactoryMatch.match_score.desc()))
    if zone:
        s = s.where(Organization.industrial_zone == zone)
    data = [{**to_dict(m), "factory": {
        "id": str(o.id), "name_ar": o.name_ar, "industrial_zone": o.industrial_zone, "governorate": o.governorate,
        "about_ar": o.about_ar, "iso_certifications": o.iso_certifications, "is_verified": o.is_verified,
        "machines": [to_dict(x) for x in db.scalars(select(FactoryMachine).where(FactoryMachine.organization_id == o.id))]}}
        for m, o in db.execute(s).all()]
    return ok(data)


@router.post("/{request_id}/matches/refresh")
def refresh(request_id: UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    r = _owned(db, request_id, user)
    n = run_matching(db, r)
    db.commit()
    return ok({"matches_count": n})


@router.post("/{request_id}/matches/{factory_id}/request-quote", status_code=201)
def request_quote(request_id: UUID, factory_id: UUID, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    r = _owned(db, request_id, user)
    if not db.scalar(select(OemFactoryMatch.id).where(OemFactoryMatch.oem_request_id == r.id,
                                                      OemFactoryMatch.factory_org_id == factory_id)):
        raise not_found("المصنع ليس ضمن المصانع المقترحة")
    subject = f"طلب تصنيع {r.request_code}: {r.product_name_ar}"
    t = db.scalar(select(NegotiationThread).where(NegotiationThread.buyer_org_id == user.org.id,
                                                  NegotiationThread.supplier_org_id == factory_id,
                                                  NegotiationThread.subject_ar == subject))
    if not t:
        t = NegotiationThread(buyer_org_id=user.org.id, supplier_org_id=factory_id, subject_ar=subject)
        db.add(t)
        db.flush()
        db.add(NegotiationMessage(
            thread_id=t.id, sender_user_id=user.id, sender_org_id=user.org.id,
            attachment_asset_ids=r.attachment_asset_ids,
            body=f"{subject}\nالكمية: {r.quantity:g} {r.unit}\nالخامات: {r.required_materials_ar}\n{r.technical_specs_ar}"))
        notify_org(db, factory_id, "message", "طلب عرض سعر للتصنيع", subject)
        db.commit()
    return ok({"thread_id": str(t.id)})
