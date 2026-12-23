from uuid import UUID
from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session
from app.core.dependencies import CurrentUser, current_user, optional_user, rate_limit
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.db.session import get_db
from app.models.models import StorageAsset
from app.schemas.schemas import UploadComplete, UploadRequest
from app.services import assets
from app.services.supabase import Supabase, get_supabase
from app.utils.common import get_or_404, ok, to_dict

router = APIRouter(prefix="/files", tags=["Files"])
DIRECT_LIMIT = 4 * assets.MB  # Vercel caps request bodies at about 4.5 MB
limit = Depends(rate_limit("upload", 30))


def _record(db, user, purpose, path, filename, mime, size, sb):
    kind = assets.PURPOSES[purpose][2]
    a = StorageAsset(owner_user_id=user.id, organization_id=user.org.id if user.org else None, bucket_kind=kind,
                     bucket_name=assets.BUCKETS[kind], object_path=path, original_filename=filename, mime_type=mime,
                     file_size_bytes=size, is_confidential=kind == "private_docs")
    db.add(a)
    db.commit()
    url = None if a.is_confidential else sb.public_url(a.bucket_name, path)
    return ok({**to_dict(a), "url": url}, "تم رفع الملف")


@router.post("/upload-url", dependencies=[limit])
def upload_url(body: UploadRequest, user: CurrentUser = Depends(current_user), sb: Supabase = Depends(get_supabase)):
    """Step 1 of direct-to-Storage upload (required for files over 4 MB)."""
    ext = assets.check_name_size(body.filename, body.size, body.purpose)
    path = assets.new_path(user.id, body.purpose, ext)
    bucket = assets.BUCKETS[assets.PURPOSES[body.purpose][2]]
    return ok({"upload_url": sb.signed_upload_url(bucket, path), "object_path": path,
               "content_type": assets.MIME[ext], "method": "PUT"})


@router.post("/complete", status_code=201, dependencies=[limit])
def complete(body: UploadComplete, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db),
             sb: Supabase = Depends(get_supabase)):
    """Step 2: verify what was really stored, then register it."""
    if not assets.owns_path(user.id, body.object_path, body.purpose):
        raise forbidden("مسار غير صالح")
    ext = body.object_path.rsplit(".", 1)[-1]
    bucket = assets.BUCKETS[assets.PURPOSES[body.purpose][2]]
    size, head = sb.inspect(bucket, body.object_path)
    try:
        assets.check_name_size(body.object_path, size, body.purpose)
        assets.check_content(ext, head)
    except AppError:
        sb.remove(bucket, body.object_path)
        raise
    return _record(db, user, body.purpose, body.object_path, body.filename, assets.MIME[ext], size, sb)


@router.post("", status_code=201, dependencies=[limit])
def direct(purpose: str = Form(...), file: UploadFile = File(...), user: CurrentUser = Depends(current_user),
           db: Session = Depends(get_db), sb: Supabase = Depends(get_supabase)):
    if purpose not in assets.PURPOSES:
        raise bad_request("purpose غير صالح")
    data = file.file.read(DIRECT_LIMIT + 1)
    if len(data) > DIRECT_LIMIT:
        raise AppError(413, "استخدم /files/upload-url للملفات الأكبر من 4 ميجابايت", "file_too_large")
    name = (file.filename or "file")[-200:]
    ext = assets.check_name_size(name, len(data), purpose)
    assets.check_content(ext, data[:16])
    path = assets.new_path(user.id, purpose, ext)
    sb.upload(assets.BUCKETS[assets.PURPOSES[purpose][2]], path, data, assets.MIME[ext])
    return _record(db, user, purpose, path, name, assets.MIME[ext], len(data), sb)


@router.get("/{asset_id}/url")
def url(asset_id: UUID, user: CurrentUser | None = Depends(optional_user), db: Session = Depends(get_db),
        sb: Supabase = Depends(get_supabase)):
    a = get_or_404(db, StorageAsset, asset_id)
    if not assets.can_read(db, user, a):
        raise not_found()
    if not a.is_confidential:
        return ok({"url": sb.public_url(a.bucket_name, a.object_path), "expires_in": None})
    return ok({"url": sb.signed_url(a.bucket_name, a.object_path, 300), "expires_in": 300})


@router.delete("/{asset_id}")
def delete(asset_id: UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db),
           sb: Supabase = Depends(get_supabase)):
    a = get_or_404(db, StorageAsset, asset_id)
    if a.owner_user_id != user.id and not user.is_admin:
        raise not_found()
    from sqlalchemy import select
    from app.models.models import FactoryVerification, NegotiationMessage, OemRequest, Rfq
    for model, col in ((Rfq, Rfq.attachment_asset_ids), (OemRequest, OemRequest.attachment_asset_ids),
                       (NegotiationMessage, NegotiationMessage.attachment_asset_ids),
                       (FactoryVerification, FactoryVerification.document_asset_ids)):
        if db.scalar(select(model.id).where(col.contains([a.id])).limit(1)):
            raise conflict("الملف مرتبط بسجل ولا يمكن حذفه")
    sb.remove(a.bucket_name, a.object_path)
    db.delete(a)
    db.commit()
    return ok(message="تم الحذف")
