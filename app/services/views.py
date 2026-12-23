"""Public serialisers: they decide which columns leave the API."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.models import Listing, Organization, Sector, StorageAsset
from app.services.supabase import Supabase
from app.utils.common import to_dict

PRIVATE_ORG = ("owner_user_id", "commercial_registry", "industrial_registry")


def asset_url(a: StorageAsset | None, sb: Supabase):
    return sb.public_url(a.bucket_name, a.object_path) if a and not a.is_confidential else None


def org_card(db: Session, o: Organization, sb: Supabase):
    d = to_dict(o, PRIVATE_ORG)
    sector = db.get(Sector, o.sector_id) if o.sector_id else None
    d["sector"] = {"id": str(sector.id), "slug": sector.slug, "name_ar": sector.name_ar} if sector else None
    d["cover_url"] = asset_url(db.get(StorageAsset, o.cover_asset_id), sb) if o.cover_asset_id else None
    d["main_products"] = list(db.scalars(select(Listing.title_ar).where(
        Listing.organization_id == o.id, Listing.is_active).order_by(Listing.created_at.desc()).limit(3)))
    return d


def listing_view(l: Listing, sb: Supabase, detail=False):
    d = to_dict(l)
    media = sorted(l.media, key=lambda m: (not m.is_primary, m.sort_order))
    d["image_url"] = asset_url(media[0].asset, sb) if media else None
    o = l.organization
    d["organization"] = {"id": str(o.id), "name_ar": o.name_ar, "name_en": o.name_en, "governorate": o.governorate,
                         "industrial_zone": o.industrial_zone, "is_verified": o.is_verified,
                         "response_time_hours": o.response_time_hours}
    d["sector"] = {"id": str(l.sector.id), "slug": l.sector.slug, "name_ar": l.sector.name_ar}
    if detail:
        d["price_tiers"] = [to_dict(t) for t in l.price_tiers]
        d["media"] = [{"id": str(m.id), "asset_id": str(m.asset_id), "url": asset_url(m.asset, sb),
                       "is_primary": m.is_primary, "sort_order": m.sort_order} for m in media]
    return d
