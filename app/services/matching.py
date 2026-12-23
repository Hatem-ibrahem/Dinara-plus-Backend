"""Rule based OEM matching. Score = sector 40 + materials/processes 35 + capacity 15 + certification 10."""
import re
from datetime import date
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from app.models.models import (FactoryMachine, Listing, OemFactoryMatch, OemRequest, Organization,
                               ProductionCapacity)


def tokens(text: str) -> set[str]:
    words = re.findall(r"[\w\u0600-\u06FF]{3,}", (text or "").lower())
    return {w[2:] if w.startswith("ال") and len(w) > 4 else w for w in words}


def run_matching(db: Session, req: OemRequest) -> int:
    db.execute(delete(OemFactoryMatch).where(OemFactoryMatch.oem_request_id == req.id))
    orgs = db.scalars(select(Organization).where(Organization.org_type == "factory", Organization.is_verified,
                                                 Organization.id != req.requester_org_id if req.requester_org_id else True)).all()
    wanted = tokens(f"{req.required_materials_ar} {req.technical_specs_ar}")
    materials = tokens(req.required_materials_ar)
    found = []
    for org in orgs:
        machines = db.scalars(select(FactoryMachine).where(FactoryMachine.organization_id == org.id)).all()
        caps = db.scalars(select(ProductionCapacity).where(
            ProductionCapacity.organization_id == org.id, ProductionCapacity.is_active,
            ProductionCapacity.available_to >= date.today())).all()
        sector = org.sector_id == req.sector_id or any(c.sector_id == req.sector_id for c in caps) or bool(db.scalar(
            select(Listing.id).where(Listing.organization_id == org.id, Listing.sector_id == req.sector_id,
                                     Listing.is_active).limit(1)))
        if not sector:
            continue
        profile = tokens(" ".join([org.about_ar or ""] + [f"{m.name_ar} {m.machine_type} {m.specs_ar or ''}" for m in machines]))
        hits = wanted & profile
        # full marks when every required material word appears, or five or more spec words overlap
        text_ratio = max(len(materials & profile) / len(materials) if materials else 0, min(len(hits) / 5, 1))
        score = 40 + round(35 * text_ratio, 2) + (15 if caps else 0) + (10 if org.iso_certifications else 0)
        parts = ["نفس القطاع الصناعي"]
        if hits:
            parts.append("توافق في: " + "، ".join(sorted(hits)[:5]))
        if caps:
            parts.append("طاقة إنتاجية متاحة")
        if org.iso_certifications:
            parts.append("شهادات جودة")
        days = [d for (d,) in db.execute(select(Listing.lead_time_days_max).where(
            Listing.organization_id == org.id, Listing.lead_time_days_max.is_not(None)))]
        found.append(OemFactoryMatch(oem_request_id=req.id, factory_org_id=org.id, match_score=min(score, 100),
                                     match_summary_ar=" • ".join(parts),
                                     estimated_days_min=min(days) if days else None,
                                     estimated_days_max=max(days) if days else None))
    found.sort(key=lambda m: m.match_score, reverse=True)
    db.add_all(found[:20])
    return len(found[:20])
