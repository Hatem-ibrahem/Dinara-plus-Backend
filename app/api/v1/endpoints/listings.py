from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload
from app.core.dependencies import CurrentUser, Page, optional_user, paging, seller_user
from app.core.errors import bad_request, forbidden, not_found
from app.db.session import get_db
from app.models.models import Listing, ListingMedia, ListingPriceTier, Organization, Sector
from app.schemas.schemas import ListingCreate, ListingPatch, Media, Tier
from app.services.assets import require_own_assets
from app.services.supabase import Supabase, get_supabase
from app.services.views import listing_view
from app.utils.common import get_or_404, like, ok, paginate, to_dict

router = APIRouter(prefix="/listings", tags=["Products & Materials"])
LOAD = (selectinload(Listing.media), joinedload(Listing.organization), joinedload(Listing.sector))


@router.get("")
def search(q: str | None = Query(None, max_length=100), sector: list[str] = Query([]), governorate: list[str] = Query([]),
           unit: list[str] = Query([]), kind: Literal["finished_product", "raw_material"] | None = None,
           verified: bool = False, featured: bool | None = None,
           sale_mode: Literal["all", "b2b_only", "samples_retail"] | None = None, max_moq: float | None = Query(None, gt=0),
           sort: Literal["relevance", "newest", "price_asc", "price_desc", "moq_asc"] = "newest",
           page: Page = Depends(paging), db: Session = Depends(get_db), sb: Supabase = Depends(get_supabase)):
    s = select(Listing).join(Organization, Organization.id == Listing.organization_id).where(Listing.is_active)
    if q:
        for word in q.split()[:8]:
            s = s.where(or_(Listing.title_ar.ilike(like(word)), Listing.description_ar.ilike(like(word)),
                            Listing.sku.ilike(like(word)), Organization.name_ar.ilike(like(word))))
    if sector:
        s = s.where(Listing.sector_id.in_(select(Sector.id).where(Sector.slug.in_(sector))))
    if governorate:
        s = s.where(Organization.governorate.in_(governorate))
    if unit:
        s = s.where(Listing.unit.in_(unit))
    if kind:
        s = s.where(Listing.listing_kind == kind)
    if verified:
        s = s.where(Organization.is_verified)
    if featured is not None:
        s = s.where(Listing.is_featured == featured)
    if sale_mode and sale_mode != "all":
        s = s.where(Listing.sale_mode.in_((sale_mode, "all")))
    if max_moq:
        s = s.where(Listing.moq <= max_moq)
    order = {"newest": [Listing.created_at.desc()], "price_asc": [Listing.indicative_price.asc().nulls_last()],
             "price_desc": [Listing.indicative_price.desc().nulls_last()], "moq_asc": [Listing.moq.asc()],
             "relevance": [case((Listing.title_ar.ilike(like(q or "")), 0), else_=1), Organization.is_verified.desc(),
                           Listing.created_at.desc()]}[sort]
    return paginate(db, s.order_by(*order, Listing.id).options(*LOAD), page, lambda l: listing_view(l, sb))


@router.get("/mine")
def mine(page: Page = Depends(paging), user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db),
         sb: Supabase = Depends(get_supabase)):
    s = select(Listing).where(Listing.organization_id == user.org.id).order_by(Listing.created_at.desc()).options(*LOAD)
    return paginate(db, s, page, lambda l: listing_view(l, sb, True))


def _visible(db, listing_id, user):
    l = get_or_404(db, Listing, listing_id)
    if not l.is_active and not (user and (user.is_admin or (user.org and user.org.id == l.organization_id))):
        raise not_found()
    return l


def _own(db, listing_id, user):
    l = get_or_404(db, Listing, listing_id)
    if l.organization_id != user.org.id:
        raise forbidden()
    return l


@router.get("/{listing_id}")
def detail(listing_id: UUID, user: CurrentUser | None = Depends(optional_user), db: Session = Depends(get_db),
           sb: Supabase = Depends(get_supabase)):
    return ok(listing_view(_visible(db, listing_id, user), sb, True))


@router.get("/{listing_id}/similar")
def similar(listing_id: UUID, limit: int = Query(4, ge=1, le=12), db: Session = Depends(get_db),
            sb: Supabase = Depends(get_supabase)):
    l = _visible(db, listing_id, None)
    rows = db.scalars(select(Listing).where(Listing.sector_id == l.sector_id, Listing.id != l.id, Listing.is_active)
                      .order_by(Listing.created_at.desc()).limit(limit).options(*LOAD)).unique()
    return ok([listing_view(x, sb) for x in rows])


def _check_sector(db, sector_id):
    if sector_id and not db.get(Sector, sector_id):
        raise bad_request("القطاع غير موجود")


@router.post("", status_code=201)
def create(body: ListingCreate, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db),
           sb: Supabase = Depends(get_supabase)):
    _check_sector(db, body.sector_id)
    l = Listing(organization_id=user.org.id, **body.model_dump(exclude_none=True))
    db.add(l)
    db.commit()
    db.refresh(l)
    return ok(listing_view(l, sb, True), "تمت إضافة المنتج")


@router.patch("/{listing_id}")
def update(listing_id: UUID, body: ListingPatch, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db),
           sb: Supabase = Depends(get_supabase)):
    l = _own(db, listing_id, user)
    data = body.model_dump(exclude_unset=True)
    _check_sector(db, data.get("sector_id"))
    for k, v in data.items():
        setattr(l, k, v)
    db.commit()
    db.refresh(l)
    return ok(listing_view(l, sb, True))


@router.delete("/{listing_id}")
def remove(listing_id: UUID, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    _own(db, listing_id, user).is_active = False
    db.commit()
    return ok(message="تم إيقاف المنتج")


@router.put("/{listing_id}/price-tiers")
def tiers(listing_id: UUID, body: list[Tier], user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    l = _own(db, listing_id, user)
    ordered = sorted(body, key=lambda t: t.min_qty)
    if len(ordered) > 20 or any(a.max_qty is None or b.min_qty <= a.max_qty for a, b in zip(ordered, ordered[1:])):
        raise bad_request("شرائح الأسعار متداخلة أو كثيرة")
    l.price_tiers = [ListingPriceTier(**t.model_dump()) for t in ordered]
    db.commit()
    return ok([to_dict(t) for t in l.price_tiers])


@router.post("/{listing_id}/media", status_code=201)
def add_media(listing_id: UUID, body: Media, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    l = _own(db, listing_id, user)
    require_own_assets(db, user, [body.asset_id], "public_catalog")
    if body.is_primary:
        for m in l.media:
            m.is_primary = False
    m = ListingMedia(listing_id=l.id, **body.model_dump())
    db.add(m)
    db.commit()
    return ok(to_dict(m))


@router.delete("/{listing_id}/media/{media_id}")
def del_media(listing_id: UUID, media_id: UUID, user: CurrentUser = Depends(seller_user), db: Session = Depends(get_db)):
    _own(db, listing_id, user)
    m = get_or_404(db, ListingMedia, media_id)
    if m.listing_id != listing_id:
        raise not_found()
    db.delete(m)
    db.commit()
    return ok(message="تم الحذف")
