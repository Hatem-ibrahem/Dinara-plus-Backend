from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session, selectinload
from app.core.dependencies import CurrentUser, Page, current_user, org_user, paging, seller_user
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.db.session import get_db
from app.models.models import (FactoryMachine, FactoryVerification, Listing, Organization, Sector)
from app.schemas.schemas import Machine, OrgCreate, OrgPatch, Verification
from app.services.assets import require_own_assets
from app.services.supabase import Supabase, get_supabase
from app.services.views import listing_view, org_card
from app.utils.common import get_or_404, like, ok, paginate, to_dict

router = APIRouter(tags=["Factories & Organizations"])


@router.get("/factories")
def factories(q: str | None = Query(None, max_length=100), sector: list[str] = Query([]),
              governorate: list[str] = Query([]), zone: list[str] = Query([]), verified: bool = True,
              featured: bool | None = None, page: Page = Depends(paging),
              db: Session = Depends(get_db), sb: Supabase = Depends(get_supabase)):
    s = select(Organization).where(Organization.org_type == "factory")
    if verified:
        s = s.where(Organization.is_verified)
    if featured is not None:
        s = s.where(Organization.is_featured == featured)
    if q:
        s = s.where(or_(Organization.name_ar.ilike(like(q)), Organization.name_en.ilike(like(q)),
                        exists().where(Listing.organization_id == Organization.id, Listing.is_active,
                                       Listing.title_ar.ilike(like(q)))))
    if sector:
        s = s.where(Organization.sector_id.in_(select(Sector.id).where(Sector.slug.in_(sector))))
    if governorate:
        s = s.where(Organization.governorate.in_(governorate))
    if zone:
        s = s.where(Organization.industrial_zone.in_(zone))
    s = s.order_by(Organization.is_featured.desc(), Organization.is_verified.desc(), Organization.name_ar, Organization.id)
    return paginate(db, s, page, lambda o: org_card(db, o, sb))


@router.get("/factories/{org_id}")
def factory(org_id: UUID, db: Session = Depends(get_db), sb: Supabase = Depends(get_supabase)):
    o = get_or_404(db, Organization, org_id)
    if o.org_type not in ("factory", "supplier"):
        raise not_found()
    data = org_card(db, o, sb)
    data["machines"] = [to_dict(m) for m in db.scalars(select(FactoryMachine).where(FactoryMachine.organization_id == o.id))]
    rows = db.scalars(select(Listing).where(Listing.organization_id == o.id, Listing.is_active)
                      .options(selectinload(Listing.media)).order_by(Listing.created_at.desc()).limit(50))
    data["listings"] = [listing_view(l, sb) for l in rows]
    return ok(data)


@router.post("/organizations", status_code=201)
def create_org(body: OrgCreate, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    if user.org:
        raise conflict("لديك منشأة مسجلة بالفعل")
    o = Organization(owner_user_id=user.id, **body.model_dump())
    db.add(o)
    db.commit()
    return ok(to_dict(o))


@router.get("/organizations/me")
def my_org(user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    machines = db.scalars(select(FactoryMachine).where(FactoryMachine.organization_id == user.org.id))
    return ok({**to_dict(user.org), "machines": [to_dict(m) for m in machines]})


@router.patch("/organizations/me")
def patch_org(body: OrgPatch, user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    if user.org.owner_user_id != user.id:
        raise forbidden("مالك المنشأة فقط يمكنه التعديل")
    data = body.model_dump(exclude_unset=True)
    if data.get("sector_id") and not db.get(Sector, data["sector_id"]):
        raise bad_request("القطاع غير موجود")
    if data.get("cover_asset_id"):
        require_own_assets(db, user, [data["cover_asset_id"]], "public_catalog")
    # changing legal identity invalidates a previous verification
    if any(k in data and data[k] != getattr(user.org, k) for k in ("name_ar", "commercial_registry", "industrial_registry")):
        user.org.is_verified = False
    for k, v in data.items():
        setattr(user.org, k, v)
    db.commit()
    db.refresh(user.org)
    return ok(to_dict(user.org))


@router.post("/organizations/me/machines", status_code=201)
def add_machine(body: Machine, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    m = FactoryMachine(organization_id=user.org.id, **body.model_dump())
    db.add(m)
    db.commit()
    return ok(to_dict(m))


def _own_machine(db, user, machine_id):
    m = get_or_404(db, FactoryMachine, machine_id)
    if m.organization_id != user.org.id:
        raise forbidden()
    return m


@router.put("/organizations/me/machines/{machine_id}")
def edit_machine(machine_id: UUID, body: Machine, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    m = _own_machine(db, user, machine_id)
    for k, v in body.model_dump().items():
        setattr(m, k, v)
    db.commit()
    db.refresh(m)
    return ok(to_dict(m))


@router.delete("/organizations/me/machines/{machine_id}")
def delete_machine(machine_id: UUID, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    db.delete(_own_machine(db, user, machine_id))
    db.commit()
    return ok(message="تم الحذف")


@router.post("/organizations/me/verification", status_code=201)
def submit_verification(body: Verification, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    require_own_assets(db, user, body.document_asset_ids)
    db.get(Organization, user.org.id, with_for_update=True)
    if db.scalar(select(FactoryVerification.id).where(FactoryVerification.organization_id == user.org.id,
                                                      FactoryVerification.status == "pending")):
        raise conflict("يوجد طلب توثيق قيد المراجعة")
    v = FactoryVerification(organization_id=user.org.id, submitted_by=user.id, document_asset_ids=body.document_asset_ids)
    db.add(v)
    db.commit()
    return ok(to_dict(v), "تم إرسال طلب التوثيق")


@router.get("/organizations/me/verification")
def my_verifications(user: CurrentUser = Depends(org_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(FactoryVerification).where(FactoryVerification.organization_id == user.org.id)
                      .order_by(FactoryVerification.submitted_at.desc()))
    return ok([to_dict(v, ("reviewer_id",)) for v in rows])
