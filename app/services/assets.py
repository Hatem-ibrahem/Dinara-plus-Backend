"""Upload validation and asset access control."""
import re
import uuid
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.core.errors import AppError, bad_request, forbidden
from app.models.models import (NegotiationMessage, NegotiationThread, OemFactoryMatch, OemRequest,
                               Rfq, StorageAsset)

MB = 1024 * 1024
MIME = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
        "dwg": "image/vnd.dwg", "dxf": "image/vnd.dxf", "step": "model/step", "stp": "model/step",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
MAGIC = {"pdf": [b"%PDF-"], "png": [b"\x89PNG\r\n\x1a\n"], "jpg": [b"\xff\xd8\xff"], "jpeg": [b"\xff\xd8\xff"],
         "webp": [b"RIFF"], "dwg": [b"AC10"], "step": [b"ISO-10303"], "stp": [b"ISO-10303"], "xlsx": [b"PK\x03\x04"]}
PURPOSES = {
    "catalog_image": ({"png", "jpg", "jpeg", "webp"}, 10 * MB, "public_catalog"),
    "rfq_attachment": ({"pdf", "dwg", "dxf", "xlsx"}, 25 * MB, "private_docs"),
    "oem_attachment": ({"pdf", "dwg", "dxf", "step", "stp", "png", "jpg", "jpeg"}, 25 * MB, "private_docs"),
    "verification": ({"pdf", "png", "jpg", "jpeg"}, 25 * MB, "private_docs"),
    "message_attachment": ({"pdf", "png", "jpg", "jpeg", "xlsx", "dwg", "dxf"}, 25 * MB, "private_docs"),
}
BUCKETS = {"public_catalog": "public-catalog", "private_docs": "private-docs"}


def check_name_size(filename: str, size: int, purpose: str) -> str:
    exts, max_size, _ = PURPOSES[purpose]
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in exts:
        raise bad_request(f"نوع الملف غير مسموح. المسموح: {', '.join(sorted(exts))}")
    if size <= 0 or size > max_size:
        raise AppError(413, f"حجم الملف يتجاوز {max_size // MB} ميجابايت أو الملف فارغ", "file_too_large")
    return ext


def check_content(ext: str, head: bytes):
    if ext in MAGIC and not any(head.startswith(m) for m in MAGIC[ext]):
        raise bad_request("محتوى الملف لا يطابق امتداده")


def new_path(user_id, purpose: str, ext: str) -> str:
    return f"{user_id}/{purpose}/{uuid.uuid4().hex}.{ext}"


def owns_path(user_id, path: str, purpose: str) -> bool:
    return bool(re.fullmatch(rf"{user_id}/{purpose}/[0-9a-f]{{32}}\.[a-z]{{3,4}}", path))


def require_own_assets(db: Session, user, ids: list, bucket="private_docs"):
    """A user may only attach files they (or their organisation) uploaded."""
    for asset_id in ids:
        a = db.get(StorageAsset, asset_id)
        mine = a and (a.owner_user_id == user.id or (user.org and a.organization_id == user.org.id))
        if not mine or a.bucket_kind != bucket:
            raise forbidden("ملف غير صالح أو لا تملكه")


def can_read(db: Session, user, a: StorageAsset) -> bool:
    if not a.is_confidential:
        return True
    if user is None:
        return False
    if user.is_admin or a.owner_user_id == user.id or (user.org and a.organization_id == user.org.id):
        return True
    if not user.org:
        return False
    org = user.org
    if org.is_verified:  # NDA material is shown to verified sellers only
        if db.scalar(select(Rfq.id).where(Rfq.attachment_asset_ids.contains([a.id]), Rfq.status.in_(("open", "quoted"))).limit(1)):
            return True
        if db.scalar(select(OemRequest.id).join(OemFactoryMatch, OemFactoryMatch.oem_request_id == OemRequest.id)
                     .where(OemRequest.attachment_asset_ids.contains([a.id]), OemFactoryMatch.factory_org_id == org.id).limit(1)):
            return True
    return bool(db.scalar(
        select(NegotiationMessage.id).join(NegotiationThread, NegotiationThread.id == NegotiationMessage.thread_id)
        .where(NegotiationMessage.attachment_asset_ids.contains([a.id]),
               or_(NegotiationThread.buyer_org_id == org.id, NegotiationThread.supplier_org_id == org.id)).limit(1)))
