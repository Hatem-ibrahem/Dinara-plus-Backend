from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.dependencies import rate_limit
from app.db.session import get_db
from app.models.models import (Listing, Organization, ProductionCapacity, ScrapListing, Sector, SupportRequest)
from app.schemas.schemas import Support
from app.utils.common import ok, to_dict

router = APIRouter(tags=["Public"])


@router.get("/sectors")
def sectors(db: Session = Depends(get_db)):
    factories = dict(db.execute(select(Organization.sector_id, func.count()).where(
        Organization.org_type == "factory", Organization.is_verified).group_by(Organization.sector_id)).all())
    products = dict(db.execute(select(Listing.sector_id, func.count()).where(Listing.is_active)
                               .group_by(Listing.sector_id)).all())
    rows = db.scalars(select(Sector).where(Sector.is_active).order_by(Sector.name_ar))
    return ok([{**to_dict(s), "factories_count": factories.get(s.id, 0), "listings_count": products.get(s.id, 0)}
               for s in rows])


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    """Real counters for the home, marketplace, OEM and auth pages."""
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where))
    return ok({
        "verified_factories": count(Organization, Organization.org_type == "factory", Organization.is_verified),
        "verified_suppliers": count(Organization, Organization.org_type.in_(("factory", "supplier")), Organization.is_verified),
        "active_listings": count(Listing, Listing.is_active),
        "active_scrap_listings": count(ScrapListing, ScrapListing.is_active),
        "capacity_lines": count(ProductionCapacity, ProductionCapacity.is_active),
        "industrial_zones": db.scalar(select(func.count(func.distinct(Organization.industrial_zone)))),
    })


@router.get("/filters")
def filters(db: Session = Depends(get_db)):
    def distinct(col):
        return sorted(v for v in db.scalars(select(col).distinct()) if v)
    return ok({"governorates": distinct(Organization.governorate), "industrial_zones": distinct(Organization.industrial_zone),
               "units": distinct(Listing.unit), "machine_summaries": distinct(ProductionCapacity.machine_summary_ar)})


@router.post("/support", status_code=201, dependencies=[Depends(rate_limit("support", 5, 600))])
def support(body: Support, db: Session = Depends(get_db)):
    req = SupportRequest(**body.model_dump())
    db.add(req)
    db.commit()
    return ok({"id": str(req.id)}, "تم استلام طلبك وسنتواصل معك")
