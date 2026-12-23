import math
import uuid
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session
from app.core.errors import not_found
from app.models.models import AuditLog, Notification, Organization, OrganizationMember


def plain(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (uuid.UUID,)):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, list):
        return [plain(x) for x in v]
    return v


def to_dict(obj, exclude: tuple = ()):
    return {a.columns[0].name: plain(getattr(obj, a.key))
            for a in inspect(obj).mapper.column_attrs if a.columns[0].name not in exclude}


def ok(data=None, message="تمت العملية بنجاح", meta=None):
    body = {"success": True, "message": message, "data": data}
    if meta is not None:
        body["meta"] = meta
    return body


def paginate(db: Session, stmt, page, serialize):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.scalars(stmt.offset((page.page - 1) * page.page_size).limit(page.page_size)).all()
    meta = {"page": page.page, "page_size": page.page_size, "total": total,
            "total_pages": math.ceil(total / page.page_size)}
    return ok([serialize(r) for r in rows], meta=meta)


def get_or_404(db: Session, model, id_, lock=False):
    obj = db.get(model, id_, with_for_update=True if lock else None, populate_existing=lock)
    if obj is None:
        raise not_found()
    return obj


def like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def notify(db: Session, user_id, category, title, body=None, org_id=None):
    db.add(Notification(recipient_user_id=user_id, organization_id=org_id, category=category,
                        title_ar=title, body_ar=body))


def notify_org(db: Session, org_id, category, title, body=None):
    org = db.get(Organization, org_id)
    if not org:
        return
    ids = {org.owner_user_id} | set(db.scalars(select(OrganizationMember.user_id)
                                              .where(OrganizationMember.organization_id == org_id)))
    for uid in ids:
        notify(db, uid, category, title, body, org_id)


def audit(db: Session, actor_id, action, entity_type, entity_id=None, **meta):
    db.add(AuditLog(actor_user_id=actor_id, action=action, entity_type=entity_type, entity_id=entity_id, meta=meta))


def next_code(db: Session, seq: str, prefix: str) -> str:
    n = db.scalar(select(func.nextval(seq)))
    return f"{prefix}-{date.today().year}-{n}"
